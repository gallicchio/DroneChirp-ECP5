# Thermal: both boards' heated zones, in degrees and in time (thermal agents 1-3, 2026-11-26)

This is the ECP5's copy. It began as one document for DroneChirp-ECP5 and DroneChirp-TXR (the pod), but
tools/parity_manifest.json lists docs/THERMAL.md as forked: each board keeps its own, and the two copies differ. For
the pod, read its own copy. The earlier layout study is each repo's sim/THERMAL_LAYOUT.md and docs/LAYOUT.md
"Thermal".

- Thermal agent 1 (from about 10:40): the cover's per-case h, the robust searches, the lab fan, the bring-up h
  measurement, F401's cap on the pod (sections 1-7).
- Thermal agent 2 (from about 11:55): F1301's and the USB-attached caps on the ECP5 (section 7), the acceptance in
  time (section 8), the layout levers and the proposals (sections 9-10).
- Thermal agent 3 (from about 13:55): the pod's 9 mm roof foam as drawn (h 3.84) and its 7.5 W heater cap (7.1, 10.2,
  10.3); the ECP5's t2 #1 as placed in pl_tap4, and its gains (10.1, 10.3).
- Thermal agents T1 and T2 (2026-12-01): level in the gate and pl_t1 (12), the wait before a map (13), the set point
  per campaign (14), the pass devices' two-line Tj gate, the fault in time and a shorted device (15).
  docs/CAMPAIGN.md is the campaign's own guide, shared by both boards.

## 0. Where it stood on 2026-11-26 (thermal agent 2, at hand-back)

**Superseded for the ECP5 by sections 11.5-15 (2026-12-01):** the heaters re-ranked once more (pl_t1, section 12),
the frozen 8-layer placement's figures (section 12), the set point per campaign (14), the BUK98150-55A/CUF pass
devices and their Tj gate (11.5, 15), and the heaters' supply cut on THERM_N (15). This section is the 11-26 record.

- **Both boards meet the gate as laid out today:** ECP5 (t2 #1 as placed in pl_tap4, cover as built) P2f 3.49 ps;
  pod (f953, 9 mm roof foam as drawn, h 3.84, 7.5 W) 4.00 ps, against 4.6 ps worst over the variants. **The ECP5 now
  meets its P3 / P4 targets too** (6.07 / 1.41 ps against 7.0 / 1.5; pl_tap1's heaters gave 9.82 / 3.05 ps): all 24
  heater elements moved to the timing-searched t2 #1 (section 10.1).
- **F1301 -> Littelfuse 0437008.WR (C206954)**, the firmware cap retuned as the second line (7.4). Since 2026-12-24
  Schurter 3413.0327.22, for its breaking capacity.
- **Foam:** ECP5 as built; pod 9 mm roof foam as drawn, whose cut-outs bring flight h to 3.84, so the pod's heater cap
  is now 7.5 W (10.2). **Gains** re-derived on those models (10.3).
- **The gate is timing (coordinator, 2026-11-26): P2f <= 4.6 ps worst over the variants** (section 8). P3 and P4 are
  targets; P1 and P2 are reported until the LMX2572's and NB7V52M's tempcos are measured (section 6, step 6).
- **Firmware (ECP5):** F1301's input-current cap and a live drone-with-USB cap (section 7); make test 10,625 checks
  (pod 16,241), 0 failures.
- **Why the paths that fail fail:** P1 and P2 on the PLL's 2.5 ps/C (a sibling's figure) and the NB7V52M's 1.2 ps/C
  bound (its sibling 0.09); the ECP5's P3 and P4 on the delay chip and the monitor sampler, both on the bottom near
  heater elements.

## 1. The model change (thermal agent 1, done)

- **sim/thermal.py `CASES`:** each case carries its own `h_zone`, `h_rest` and `g_standoff` (W/K a hole). `assemble()`
  takes a case's `g_connector`, `g_standoff` and `g_sma` when it has them.
- **The covers' values**, all estimates, from mech/'s 1-D `h_eff()` (kept as `thermal.h_cover()`):

  | | ECP5, lab still | ECP5, flight | pod, lab still | pod, flight |
  |---|---:|---:|---:|---:|
  | h over the zone (W/m2 K, both faces' mean) | 3.17 | 4.30 | 3.20 (top 3.33, bottom 3.07) | 4.35 (4.58, 4.11) |
  | h outside the zone | 8 (open guards) | 30 | 9 (bare board) | 35 |
  | each hole | 0.08 W/K (six brass standoffs to the frame) | 0.08 | 0.04 W/K (two, to the Brain-1) | 0.04 |

  - The cross-section: board, the air gap (conduction plus radiation at e 0.9), PE foam (k 0.038), 1.6 mm PETG (k 0.20),
    the outside air (h 9 still, 35 prop wash). ECP5: roof 3 mm of foam over 8.8 mm of air, floor 6 mm over 2.4 mm. Pod
    (round eight): roof 3 mm over 8.8 mm, floor 6 mm over 2.0 mm.
  - Left out: air exchange (the gaskets and glands fitted), the side walls, 2-D spreading in the shell.
- **`thermal.SINGLE_H`:** the model of the 2026-11-25 acceptance (h 4 over the zone in every cover case), as per-case
  overrides. **Check:** under `--model single-h` both accepted layouts come out as accepted: ECP5 1.43 / 1.91 C, pod
  1.39 / 1.18 C; all 35 parts to 0.00 C, the group powers to under 0.001 W.
- **sim/thermal_layout.py:** `Plate` and `Model` build each case from its own values. `--model single-h`, `--robust
  LABEL ...` (the worst over variants; every rule holds in each), `--h-sens`, `--zone-h`, `--part-at`, `--lab-still`.
  `sensitivity_variants()` (used by `--show`) moves each h +-25 % and the cover's inputs.
- **firmware/tools/heater_design.py** solves on the model its layout file was saved with (files without one: single-h).

## 2. The accepted layouts on the cover's model (thermal agent 1)

ECP5: build/placement_thermal_cover.json (a frozen copy of build/pl_tap1.json, 09:54; no heater or sensor moved). Pod:
f953 as placed, build/placement_thermal_cover.json (10:26).

| | ECP5 | pod |
|---|---|---|
| nominal, still-air lab: prop wash / hot day | 2.30 / 2.62 C, 6.99 W, hottest part 84.6 C | 2.76 / 0.69 C, 7.48 W against its 7.2 W |
| regulates from .. to (air) | -1.4 .. 40.1 C | 1.8 .. 42.4 C within 7.2 W |
| worst with one h +-25 % | 5.00 C (flight zone h +25 %: loop 1 at its 2.5 W) | 9.99 C (flight zone h +25 %: every group at 2.0 W) |

## 3. Why no heater layout passes +-25 % on h: the heat balance (thermal agent 1)

The heaters' total with every loop at 65 C, negative allowed (layout-insensitive: heat in = heat out):

| | ECP5 lab / prop wash / hot day | pod lab / prop wash / hot day |
|---|---|---|
| nominal | 1.11 / 7.12 / 0.21 W | 1.96 / 7.17 / 1.17 W |
| flight zone h -25 % | - / 5.76 / **-0.35** | - / 5.93 / 0.68 |
| flight zone h +25 % | - / 8.46 / 0.75 | - / **8.35** / 1.71 |

- **ECP5: the hot day is bounded by the zone's own 3.74 W** (the PLL, the fan-outs, four NB7V52Ms, the delay chip U105,
  the REFCLK buffer U104, the monitor sampler U1403).
- **Pod: prop wash's budget binds.** 7.2 W is the 5 V supply's (1.78 A against SYZYGY's 2 A and F401), not the
  drivers'. 8.0 W declined. (Since raised to 7.5 W, 1.84 A, for the foam as drawn: 10.2.)
- **Rejected:** moving U104 and U1403 out of the ECP5's zone (57 ps and 36 ps of drift over the 30 C cold-end swing);
  a 68/70 C set point (the hottest part 87.9-90.7 C; the LMX2572, ADCLK944 and NB7V52M are 85 C parts); 1 oz inner
  copper on the ECP5 (hot day 1.2 C, but prop wash needs 10 W).

## 4. Decisions (coordinator, 2026-11-26)

1. **Calibrate in the lab with the fan on the cover** (sim/PATH_MODEL.md 10.4: one 120 mm fan, 5.5 +- 1 m/s). The
   model's lab case is `"lab, fan, cover"`: flight's h with 22 C air. `--lab-still` keeps the old case.
2. **Design for +-10 % on flight h and +-25 % on the lab's**, each cover's h measured at bring-up and the foam trimmed
   (section 6).
3. **Pod: thicker roof foam is the preferred fix for its budget;** F401 kept with a firmware cap (section 7.1).
4. **ECP5: uprate F1301** (thermal agent 2's finding; section 7.3), the firmware cap as the second line.
5. **The acceptance is timing** (thermal agent 2's recast, section 8): **P2f at or below 4.6 ps, worst over the
   variants, is the gate on both boards.** P3 and P4 are targets. P1 and P2 are reported, not gated, until the
   LMX2572's and NB7V52M's delay tempcos are measured (section 6, step 6). The +-1.6 C is retired as a gate.
6. **Keep the accepted layouts** (ECP5 pl_tap1's, pod f953) unless a timing search improves P3/P4 without worsening
   P2f. The pod's 6 mm roof foam if it also eases its 7.2 W budget at flight h +10 %.
7. **Pod: the heaters' total cap is 7.5 W** with the 9 mm roof foam as drawn (h 3.84; section 10.2), and the DNA's
   5 V load 1850 mA. Foam-core caps are kept as an available margin, not fitted.
8. **ECP5: the heaters re-placed to t2 #1** (build/pl_tap4.json; section 10.1).

## 5. The searches (results in build/thermal_cover/ and build/thermal_timing/)

| board | run | model | robust to | objective | best worst-case |
|---|---|---|---|---|---|
| ECP5 | s_nom | cover, still-air lab | nominal | C | 1.38 C, one hot-day group at -0.01 W (score 2.52) |
| ECP5 | s_rob | cover, still-air lab | lab and flight zone h +-25 % | C | 2.94 C, negative powers: infeasible |
| ECP5 | l3_rob | lab fan, floor foam 3 mm (h 4.79) | lab +-25 %, flight +-10 % | C | 2.34 C nominal, **2.65 C**; 3.60 / 7.37 / 0.44 W |
| ECP5 | l3b_rob | as l3, 20 kicks, 4 starts | as l3 | C | 1.98 C nominal, **2.49 C** (from l3_rob #2; 2604 s); hottest 84.9 C |
| ECP5 | t1 | as l3 | as l3 | **timing**, every path | stopped (P1/P2's bounds drove the score; not gated) |
| ECP5 | **t2** | as l3 | as l3 | **timing**, P2f/P3/P4 | **every path within budget**: P2f 3.47, P3 5.42, P4 1.26 ps (section 9) |
| ECP5 | t3 | the cover as built (h 4.30) | as l3 | timing, P2f/P3/P4 | 108-110 % (P2f 4.95 ps): the hot day's 0.05 W floor dominated at 4.30 |
| pod | s_nom | cover, still-air lab, 7.2 W | nominal | C | 3.32 C, every group at 1.8 W in prop wash |
| pod | g9_rob | lab fan, roof foam 9 mm (h 3.56) | lab +-25 %, flight +-10 % | C | 3.40 C nominal, **3.75 C**; 3.03 / 6.17 / 0.81 W |
| pod | g6_rob | roof foam 6 mm (h 3.83), 20 kicks | as g9 | C | stopped in its polish (9 mm decided; best start score 3.06) |
| pod | t1, t2 | roof foam 6 mm (h 3.83) | as g9 | timing | stopped: f953 already meets the gate and the target |

- The ECP5 never met +-1.6 C on both flight cases, even on the single-h model (1.8-1.9 C); the pod's f953 met it
  there (1.53 C) after seven rounds.
- The ECP5's limit: on the hot day its heaters fall to 0.2-0.4 W, so the zone's field is the parts' own; in the lab it
  is the parts' plus 3.6 W of heaters. Four groups of six elements can't make the difference uniform.

## 6. Bring-up: measure each cover's h, then trim the foam (thermal agent 1)

1. Fit the cover, the foam as built, the gaskets and glands; the board on its stand, the air at 22 +- 2 C.
2. Run the loops at 65 C. After 30 min of steady state, log the four groups' powers (HEATER_MW) and the air
   temperature: in still air (no drafts), then with the calibration fan (PATH_MODEL.md 10.4).
3. Fit h: `sim/thermal_layout.py --show <layout> --zone-h L,F` at a few h; pick the h whose total power matches each
   measurement. Near the design point dP/dh is about 0.85 W per W/m2 K at 22 C, still or fanned.
4. Flight's h is the fanned one (the same outside air), corrected by the anemometer if the fan was off its 5.5 m/s.
5. More than 10 % off the design's flight h: change the foam, from the 1-D options below.

| ECP5 roof foam (gap) | floor foam (gap) | lab still h | flight h |
|---|---|---:|---:|
| 3 mm (8.8) | 6 mm (2.4) | 3.17 | 4.30 (as built) |
| 1.5 mm (10.3) | 6 mm | 3.38 | 4.73 |
| 3 mm | 4.5 mm (3.9) | 3.27 | 4.49 |
| 3 mm | 3 mm (5.4) | 3.43 | 4.79 (l3's design point) |
| 1.5 mm | 3 mm | 3.64 | 5.21 |
| 6 mm (5.8) | 6 mm | 2.88 | 3.78 |

| pod roof foam (gap), floor 6 mm (2.0) | lab still h | flight h |
|---|---:|---:|
| 3 mm (8.8, round eight) | 3.20 | 4.35 |
| 6 mm (5.8) | 2.91 | 3.83 |
| 9 mm (2.8; cut round the cans' 3.15 mm, mech to check) | 2.74 | 3.56 |
| 9 mm as drawn (its cut-outs and the ten capped ports; mech/check_cover.py, cell by cell) | 2.88 | **3.84** (4.01 at e 0.9 everywhere) |
| 9 mm as drawn, foam-core caps (not fitted) | | about 3.74 |

- Stock: ECP5 roof 1.5 / 3 / 6 mm, floor 3 / 4.5 / 6 mm; pod roof 3 / 6 / 9 mm.

6. **Measure the two unpublished delay tempcos on the first board** (coordinator, 2026-11-26), which gate P1 and P2:
   the LMX2572's REF-to-RFout delay and the NB7V52M's clock-to-Q against temperature.
   - **The step:** hold the zone at 63, 65 and 67 C (SETPOINT; the loops settle in about 10 min), or warm one region
     with one group at a fixed power, and log each step's phase.
   - **The readback:** the transmit monitor and the injection fold (FRONTEND.md 1.5: the flip-flop against its sampler
     to 0.04-0.07 ps in 1 s) on the ECP5; on the pod the fold, and the chirp's phase at the jack against REF IN on a
     scope or VNA locked to the same reference. The four TMP117s and the TMP1075s give each part's temperature.
   - **What it gives:** ps/C for the PLL (today the LMX2594's 2.5) and the NB7V52M (today the 1.2 bound; its sibling
     0.09). Put them in sim/thermal_timing.py's TEMPCO, rerun it, and gate P1 and P2 if the budgets then hold.

## 7. The input paths against temperature, and their firmware caps

### 7.1 Pod: F401, the 5 V PTC (thermal agent 1; fault found and capped)

- **F401** (ASMD1206-200, +5V_SZG to +5V, on the tongue at (28.5, 2.6), outside the cover; U515, a TMP1075 at (28, 8),
  reads within about 1 C of it). Datasheets: datasheets/ASMD1206-200_JDTfuse.pdf and ASMD1206_JDTfuse_2026.pdf.

  | ambient (C) | -40 | -20 | 0 | 25 | 40 | 50 | 60 | 70 | 85 |
  |---|---|---|---|---|---|---|---|---|---|
  | hold (A) | 2.88 | 2.63 | 2.34 | 2.00 | 1.74 | 1.58 | 1.42 | 1.17 | 0.93 |

- **The fault:** a warm-up at the 7.2 W cap draws 1.78 A, over the hold above 37.7 C (the bench: F401 at 41.5-45.6 C;
  hot day 49 C). Steady regulation (0.6-0.8 A) is within it everywhere.
- **The cap (firmware, done):** v5 x (0.9 x I_hold(T_U515) - I_other): 7.3 W at 25 C, 5.77 W at 45 C, 5.05 W at 55 C,
  3.57 W at 70 C and above (config.h "F401", heater_fuse_cap_mw(), sensors_tmpx_c100()).
- **What it costs:** without the cover on the bench the zone stays below the set point (6.0 W allowed, 6.5 W needed).
- **With the 7.5 W cap (thermal agent 3):** a warm-up draws 1.84 A, over the hold above 34 C; this cap falls below 7.5 W
  above U515 21.8 C (7.3 W at 25 C). In the model (f953, h 3.84) U515 reads 13.1 C in prop wash (F401 11.6 C) in every
  flight-h variant: the cap there is 5 V x (0.9 x 2.16 - 0.34) = 8.0 W, so 7.5 W governs and the draw is 85 % of the
  hold. Lab fan: U515 38.8 C, 6.2 W allowed against 3.5-4.3 W needed; hot day 49.6 C, 5.4 W against 1.15 W.
- **Alternative, not adopted:** ASMD1206-260-6V (same footprint; 2.60 / 2.23 / 2.03 / 1.87 A at 25 / 40 / 50 / 60 C).

### 7.2 ECP5: no PTC; the regulators' limits have margin (thermal agent 1)

- TPS2121 limits over TJ -40 to 125 C: U1304 4.6-5.8 A against at most 2.86 A; U1311 2.86-3.81 A against 2.0 A.
- The LM76005 bucks: U1313's peak 2.75 A against a 4.5 A minimum.

### 7.3 ECP5: F1301, the drone input's fuse (thermal agent 2)

- **The part today:** Littelfuse 0466005.NRHF (466 Series, 1206 thin film, very fast-acting, 5 A, 32 V, one-shot), at
  (16.5, -60.5) under the XT30's + pin. Datasheet from LCSC: datasheets/0466005.NRHF_C57525.pdf (text in
  datasheets/txt/).
- **Its re-rating** (the figure, read off; the datasheet's example agrees: 70 C gives 0.75 x 0.80), on top of
  Littelfuse's 75 % for continuous use:

  | ambient (C) | -40 | -20 | 0 | 25 | 40 | 50 | 60 | 70 | 80 |
  |---|---|---|---|---|---|---|---|---|---|
  | % of rating | 115 | 112 | 107.5 | 100 | 94.5 | 90 | 85.5 | 80 | 75 |
  | continuous, 5 A part (A) | 4.31 | 4.20 | 4.03 | 3.75 | 3.54 | 3.38 | 3.21 | 3.00 | 2.81 |

- **Its temperature in the model** (accepted layout, the cover's h): lab with the fan 29 C, prop wash 7.5 C, hot day in
  flight 47 C; **parked in still 40 C air (the hottest case) 62 C**. U1413, 5.7 mm away, reads 1.7-3 C above it.
- **The finding:** the board alone at maximum load on a 2S pack at 6.0 V draws 2.65 A (docs/POWER_BUDGET.md: 15.9 W),
  and with a 9 W warm-up 4.50 A. Against 3.75 A at 25 C and 3.21 A at 62 C (continuous), F1301 is undersized for 2S
  whatever the heaters do. **Coordinator: uprate it (the primary fix); the firmware cap stays as the second line.**
  The replacement: section 7.4.
- **The firmware cap (done; config.h "F1301", heater.c heater_fuse_in_*, app.c fuse_limiter):**
  - The drone current (U1302, INA226 0x44) held at or below 0.7 x 0.75 x I_rated x K(T), T from U1413 (TMP1075 0x5D).
    With the 5 A part: 2.63 A at 25 C, 2.36 A at 50 C, 2.10 A at 70 C and above.
  - Each telemetry cycle: target = heater power now + (I_lim - 50 mA - I_in) x V_in x 0.85; down at once above I_lim,
    up with a 1 s time constant below I_lim - 100 mA, held between.
  - U1413 unreadable: the 70 C point. U1302 unreadable: 0.85 x 6.0 V x I_lim less +5V_BUCK's power.
  - Cost with the 5 A part on 2S at 6.0 V: in prop wash (U1413 near 9 C, I_lim 2.75 A) the heaters get about 5 W of
    the 7 W needed at POWER_BUDGET's 1.94 A board; at maximum board load none. From about 7.0 V at typical load, and
    on 3S and up always, it does not bind.
  - Tests: test_heater.c t_fuse_in (2S at 6.1 V in prop wash: held at 2706 mA under a 2749 mA limit, 7.15 W of heat at
    the sim's 1.6 A board; a 60 C fuse, a 0.4 A load step, U1413 and U1302 silent).
- **The drone-with-USB cap, now live** (config.h USB_ATTACHED_*, heater_usb_attached_cap_mw): (2.7 A - U411's +5V
  current) x 4.6 V, in place of the fixed 7 W (HEATER_DRONE_WITH_USB_MW), which assumed a 1.6 A board and at
  POWER_BUDGET's 1.94 A put 3.46 A on a 3 A source when the drone dropped.
  - 3.5 W at 1.94 A, 5.06 W at 1.6 A, 0 W above 2.7 A; U411 unreadable: no heat. The heaters are current sinks set at
    +5V_HEAT's 5 V, so 4.6 V leaves 8 % in hand.
  - In the sim the drone-loss step on VBUS is 2612-2676 mA at boards of 1.6-2.4 A. Test: test_power.c
    t_usb_attached_live.
  - sim/power_budget.py reads it, and docs/POWER_BUDGET.md and docs/INTERFACES.md (SOURCE_CAP_MW, HEATER_MAX_MW) say
    so; doc_check: 0 stale.

### 7.4 ECP5: the uprated F1301 (thermal agent 2; sent to the coordinator for the layout agent's swap)

**Replaced on 2026-12-24 by Schurter 3413.0327.22 (C3161518, 8 A, time-lag):** the 437 breaks 50 A only, and a drone's
pack can give several hundred. The UST 1206 series breaks 750 A at 32 V DC and 400 A at 42 V DC (tau under 0.1 ms), on the
same pads. Its derating is a little steeper (0.855 at 62 C): 0.75 x 8 A x 0.855 = 5.13 A against 4.50 A, 1.14x. The
firmware's cap has its curve (config.h FUSE_IN_PART 3413: 4.20 A at 25 C, 3.80 A at 50 C, 3.44 A at 70 C and above).
JLCPCB had 115 on that day; the 10 A part 3413.0328 (C3166443) had 4,777, and puts the shunt at its 1 W. The rest of this
section is the choice of 2026-11-26.

**The rule (coordinator):** maximum board load plus a 9 W warm-up at 6.0 V (4.50 A) under 0.75 x the fuse's re-rated
rating at 62 C, with the XT30 and the harness within their ratings. On a 466-like curve (85 % at 62 C) that needs 7.1 A
of rating or more.

**The choice: Littelfuse 0437008.WR, LCSC C206954** (3110 at JLCPCB on 2026-11-26, Extended like the 466, about
$0.20). 437 Series, 1206 ceramic, fast-acting, 8 A, 32 V AC / 35 V DC, 50 A interrupting at 35 V DC, 8.0 mohm,
7.23 A2s, -55 to 150 C; datasheets/0437008.WR_C206954.pdf.

- **Its re-rating** (read off the figure; the datasheet's 75 C example, 0.85, agrees), on top of Littelfuse's 80 % for
  continuous use:

  | ambient (C) | -40 | -20 | 0 | 25 | 40 | 50 | 60 | 62 | 70 | 80 |
  |---|---|---|---|---|---|---|---|---|---|---|
  | % of rating | 125 | 116 | 108 | 100 | 95 | 92 | 89.4 | 88.9 | 87 | 84.7 |

- **Against the rule:** 0.75 x 8 A x 0.889 = 5.33 A at 62 C against 4.50 A: 1.19x (1.26x on Littelfuse's own 80 %).
  The 466 there: 3.2 A, 0.71x. The 7 A sibling (0437007.WR, C99542) passes by only 4 %.
- **The same pads:** its recommended land (1.00 x 1.80 mm, 1.50 mm gap) sits on F1301's Fuse_1206_3216Metric pads
  (1.25 x 1.75 mm at +-1.40 mm). No footprint change.
- **The XT30 and the harness:** XT30PW-M 15 A rated (UL1977), 30 A for 1 min; silicone leads 15 A or more at 18 AWG,
  20 A or more at 16 AWG. Both out-rate the fuse, which still protects them.
- **The INA226 shunt** (10 mohm, 1 W, 1206) takes 0.64 W at the fuse's 8 A; a 10 A fuse would put it at its 1 W, the
  reason for not going higher.
- **Inrush:** the LM74800-limited inrush is about 0.0008 A2s, nothing against any candidate's I2t.
- **Alternatives surveyed, all drop-ins** (datasheets saved): 0501010.WR1 (C207003, 10 A, 150 A at 32 V DC, the shunt
  at 1 W); 0458008.DR (C187562, the flattest curve, 96 % at 70 C, a taller body); 0440008.WR (C206974); AEM
  AF1206F8.00TM (C311032); JDT JFC1206-1800FS (C136353, 47k in stock, no continuous rule stated); Schurter 3413.0328.24
  (C3166443, 750 A at 32 V DC, the only one rated for a LiPo-class short, $0.70, time-lag); Bourns SF-1206F700-2 and
  Eaton CC12H7A (7 A). The 466 Series stops at 5 A.
- **The firmware cap, retuned as the second line** (config.h FUSE_IN_PART 437; the 466's table kept behind 466):
  0.7 x 0.75 x 8 A x K(T): 4.20 A at 25 C, 3.86 A at 50 C, 3.65 A at 70 C and above. It does not cut in the design case
  (prop wash at maximum load on 6.0 V draws 4.0 A against 4.4 A at U1413's 9 C), and binds only warm and heavy: at
  62 C a 9 W warm-up at maximum load on 6.0 V is held to about 5.5 W, where the zone needs almost none.
- **For the board agent:** F1301's value and LCSC code in gen/ (sch_power.py's "FUSE5A" and the BOM).

## 8. The acceptance in time (thermal agent 2)

The +-1.6 C stands for a timing-drift budget. `sim/thermal_timing.py` puts each layout back in time: each timing
part's delay tempco (ps/C) times its own lab-to-flight change from the forward solve (every case and model variant),
summed along each path the calibration relies on. Every tempco is used as a magnitude and every term adds: no part
publishes a sign for its bound, so nothing may cancel.

### 8.1 The tempcos

| part | ps/C | kind | source |
|---|---:|---|---|
| LTC6957-1 (U101, the reference squarer) | 0.15 | data sheet | datasheets/6957fb.pdf: dtPD/dT at FILTB = FILTA = H, the 10 MHz setting. **DNP from 2026-12-01** (the pod's RC3 and the ECP5: REF IN reaches the LMX2572's OSCin through bypass links, and the flight reference is 125 MHz), so this term leaves P1; `sim/thermal_timing.py` still counts it, which errs high. The LMX2572's own input buffer takes its place, inside its 2.5 ps/C sibling figure |
| LMX2572 (U102, the PLL) | 2.5 | sibling | unpublished; the LMX2594's REF-to-output 2.5 ps/C (sim/consigned_parts/lab_to_flight.py) |
| ADCLK944 (U103; the ECP5's second stage U1401) | 0.075 | data sheet | adclk944.pdf Table 2: 75 fs/C |
| NB7V52M (the transmit flip-flops, the GNSS samplers, the ECP5's monitor sampler U1403) | 1.2 | bound | nb7v52m.pdf Table 5: tPD 200 typ / 350 max over -40..85 C; its sibling NBSG53A publishes 0.09 |
| LMK1D1204 (U104, the REFCLK buffer) | 1.9 | bound | lmk1d1204.pdf 6.5: tPD 0.300-0.575 ns over -40..105 C and VDD |
| MC100EP196B (U105, the ECP5's delay line) | 4.6 | data sheet | mc100ep196b-d.pdf Table 11: SETMIN 2500 / 2700 ps at 25 / 85 C (3.3 ps/C), plus the D0 step's 11 / 15 ps at the eye's D of about 20 |
| four SAWs a lane (SAFFB1G56AC0F0A) | 1.4 | assumed | FRONTEND.md 2.8: 4 x 10 ns x 35 ppm/C |
| four LNAs a lane (BGA524N6) | 0.14 | assumed | FRONTEND.md 2.8: 0.035 ps/C each |
| the passive path (balun, band switches, the row, the attenuator) | 0.3 | model | PATH_MODEL.md 5: 0.116 deg/C at about 1.2 GHz, 95 % of the coefficient draws (row A, to 350 MHz: 0.58 ps/C but 0.07 deg/C) |

### 8.2 The paths and their budgets

FRONTEND.md states no thermal-drift budget (a line for it is proposed below). It states the terms at its +-0.92 C (1.4) and a timing budget against the
system's target: 12 ps RSS and **30 ps worst-case sum against the RTK target's 33-67 ps** (4.2), so 3 ps of slack at
the lower edge. The pod's in-zone share there is 1.4 (front end) + 0.1 (passive) + 0.1 (fan-out) ps, with the fold;
the flip-flop against the sampler is 2.2 ps of thermal bound without it. Proposed budgets, lab to flight, worst case:

| path | what | terms | budget (proposed) | from |
|---|---|---|---:|---|
| **P2f** | **the chirp against the GNSS samples, the fold running** (the calibration in flight) | passive path, four SAWs, four LNAs, fan-out skew (ECP5: and U1401) | **4.6 ps** | FRONTEND 4.2's in-zone 1.6 ps plus its 3 ps of slack |
| P2 | the same without the fold | P2f's, plus the flip-flop and the sampler | 6.8 ps | P2f plus FRONTEND 1.4's 2.2 ps thermal bound |
| P1 | the chirp at the jack against REF IN (the GPSDO's time, no GNSS) | squarer, PLL, fan-out, flip-flop, passive path | 7.0 ps | the 2.6-7 ps (1.4-3.8 deg at 1.5 GHz) the design quotes (consigned_parts/README.md, JACOBS 2.3) |
| P3 | the data in the flip-flops' eye | (ECP5: delay chip,) REFCLK buffer, fan-out | a third of the margin: 7 ps (ECP5, +-21 ps at 5 Gb/s), 14.3 ps (pod, +-43 ps at 3.75 Gb/s) | the rest for the rails (power_paths.py: up to 27 %) and the FPGA's SerDes outside the zone |
| P4 | the ECP5's transmit monitor | U1403, U1401 | 1.5 ps | the monitor's own 1-2 ps |

- With GNSS (sampler A), P1's squarer, PLL and fan-out are common to the chirp and the samples and cancel; P1 matters
  only on the GPSDO's time alone. P2's flip-flop and sampler are what the fold measures (0.04-0.07 ps in 1 s).
- **The gate (coordinator, 2026-11-26): P2f <= 4.6 ps worst over the variants, both boards. P3 and P4 are targets;
  P1 and P2 are reported until the PLL's and NB7V52M's tempcos are measured.**
- **How 4.6 ps was derived:** FRONTEND.md 4.2 budgets the pod's in-zone terms at its +-0.92 C as 1.4 ps (the front
  end), 0.1 ps (the passive path; 1.0 ps with the jack, which is outside the zone and not the heaters' to hold) and
  0.1 ps (the fan-out): 1.6 ps. Its worst-case sum is 30 ps against the RTK target's 33 ps lower edge (1 cm; 4.2-4.3),
  3 ps of slack. Giving the zone that slack: 1.6 + 3.0 = 4.6 ps. P2's 6.8 ps adds FRONTEND 1.4's 2.2 ps thermal bound
  on the flip-flop against the sampler.
- **A line proposed for docs/gnss_timing/FRONTEND.md 4.2** (shared; the coordinator pushes it): "The heated zone's
  lab-to-flight drift on the non-common path, with the fold running (P2f: the passive path, the four SAWs and four
  LNAs of the lane, the fan-out's skew), is held to 4.6 ps worst case over the cover's h variants: this table's
  1.6 ps of in-zone terms at +-0.92 C plus the 3 ps between the 30 ps worst-case sum and the 33 ps target. It is the
  thermal acceptance of both boards (docs/THERMAL.md 8; sim/thermal_timing.py)."
- Each path is computed for each channel and row (P1, P2) and each lane (lane 0 with channel A); the table gives the
  worst.

### 8.3 The accepted layouts and the best robust ones, in ps (lab fan; variants: lab zone h +-25 %, flight +-10 %)

| layout | model | P1 / 7.0 | P2f / 4.6 | P2 / 6.8 | P3 | P4 / 1.5 | worst C (35 parts) |
|---|---|---|---|---|---|---|---|
| ECP5 accepted (pl_tap1) | the cover as built (h 4.30) | 4.86 / 10.49 | **2.42 / 4.00** | 4.56 / 8.58 | 5.87 / 9.82 (of 7.0) | 2.07 / 3.05 | 2.30 / 2.62 C nominal |
| ECP5 accepted (pl_tap1) | floor foam 3 mm (h 4.79) | 5.08 / 10.91 | **2.53 / 3.81** | 4.58 / 8.71 | 7.11 / 11.23 (of 7.0) | 2.23 / 3.14 | group 1 at its 2.5 W in prop wash |
| ECP5 l3_rob | floor foam 3 mm (h 4.79) | 3.95 / 9.22 | **2.88 / 4.46** | 5.43 / 8.50 | 5.18 / 7.89 (of 7.0) | 2.67 / 3.44 | 2.34 / 2.65 |
| ECP5 l3b_rob | floor foam 3 mm (h 4.79) | 3.88 / 7.79 | 2.96 / **4.88** | 5.76 / 8.08 | 2.20 / 5.20 | 1.18 / 2.17 | 1.98 / 2.49 |
| pod f953 (accepted) | round eight (h 4.35) | 4.67 / 11.29 | **2.83 / 4.29** | 4.93 / 9.31 | 3.15 / 5.86 (of 14.3) | - | 2.37 / 2.01 |
| pod f953 | roof foam 6 mm (h 3.83) | 4.76 / 9.73 | **3.05 / 4.00** | 6.54 / 9.27 | 4.49 / 6.50 | - | |
| pod f953 | roof foam 9 mm (h 3.56) | 6.41 / 11.04 | **3.07 / 3.95** | 7.70 / 10.19 | 5.32 / 7.16 | - | 2.05 / 3.42 |
| pod g9_rob | roof foam 9 mm (h 3.56) | 8.76 / 10.57 | 6.00 / **6.67** | 11.96 / 13.70 | 4.30 / 5.19 | - | 3.40 / 3.75 |
| pod f953, 7.5 W | roof foam 9 mm as drawn (h 3.84) | 4.71 / 9.69 | **3.05 / 4.00** | 6.50 / 9.24 | 4.46 / 6.48 | - | 2.58 nominal |

(each cell: nominal / worst over the variants, ps; build/thermal_cover/timing_t1.json, timing_l3b.json,
timing_acc_479.json, timing_f953_foam.log, timing_f953_{356,383,435}.json; build/thermal3/t384_c75.json)

**The foams, on the accepted layouts** (heater power in prop wash, nominal / flight h +10 %; the gate P2f worst):

| board, foam | flight h | prop wash W | hot day | P2f worst | P3 worst |
|---|---:|---|---|---:|---:|
| ECP5, roof 3 / floor 6 mm (as built) | 4.30 | 6.99 / 7.48 of 9 (group 1 at 2.5 W at +10 %) | loops 1, 4 at 0 W at -10 % | 4.00 | 9.82 |
| ECP5, roof 3 / floor 3 mm | 4.79 | 7.54 / 8.02 (group 1 at 2.5 W nominal) | every loop regulates | 3.81 | 11.23 |
| pod, roof 3 mm (round eight) | 4.35 | **7.48 / 7.82 of 7.2** (groups 2, 3 at 2.0 W at +10 %) | loop 4 at 0 W | 4.29 | 5.86 |
| pod, roof 6 mm | 3.83 | **6.88 / 7.32 of 7.2** | loop 4 at 0 W at -10 % | 4.00 | 6.50 |
| pod, roof 9 mm | 3.56 | 6.56 / 6.98 | loop 4 at 0 W in every variant | 3.95 | 7.16 |
| pod, roof 9 mm as drawn | 3.84 | **6.89 / 7.34 of 7.5** (7.2 W: capped, P2f 5.12) | loop 4 at 0 W at -10 % | 4.00 | 6.48 |

- **ECP5: keep the cover as built.** The 3 mm floor foam helps the hot day but runs group 1 out of power in prop wash
  on this layout and moves the eye (P3) the wrong way; P2f passes either way.
- **Pod: 6 mm roof foam.** It takes prop wash from 7.48 to 6.88 W at nominal h (under the 7.2 W cap) and from 7.82 to
  7.32 W at +10 % (0.12 W over: the zone then sags a little, common mode); P2f 4.00 ps. 9 mm fits +10 % but loses
  loop 4 on the hot day in every variant.

- **P2f, the path the calibration relies on, holds at today's swing** on both accepted layouts, nominal and over the
  variants. The SAWs are its largest term (1.4 ps/C).
- **The degree objective can make time worse:** g9_rob, the best degree layout for 9 mm foam (3.75 C), takes P2f to
  6.7 ps where f953 on the same model holds 3.95 ps: it let lane 1's SAWs swing 3.4-3.75 C to win elsewhere. On the
  ECP5, l3b_rob's better 2.49 C takes P2f from l3_rob's 4.46 ps to 4.88 ps (lane 1's SAWs -2.5 C in prop wash).
- **What fails over the variants, and why:**
  - P1 and P2: the PLL's 2.5 ps/C (a sibling's figure) and the two NB7V52M bounds (1.2 ps/C; the sibling 0.09). A
    measured tempco would likely clear both.
  - P3 on the ECP5: the delay chip, 4.6 ps/C, on the bottom near heater elements (+1.3 to +1.5 C in prop wash).
  - P4 on the ECP5: the monitor sampler U1403, also on the bottom near heaters (+1.7 to +2.8 C in prop wash).

## 9. The timing-weighted search (thermal agent 2)

- **sim/thermal_layout.py --objective timing:** the timing parts become observation rows beside the 35 critical
  parts; the score's main term is 2 x the worst path's drift over its budget (every row, case and variant), with
  0.25 x the critical parts' worst C beside it (--c-weight); --paths picks the paths scored. Every other rule is as
  before (powers, loops, strings, 85 C). **Checked:** its numbers for t2's layouts equal thermal_timing.py's direct
  solve (P2f 3.47, P3 5.42, P4 1.26 ps both ways).
- **--groups 5** (a what-if, not run: the coordinator held it back unless P2f failed): a fifth group (R550-R554, Q505)
  and a fifth loop sensor (U514 on the ECP5, U516 on the pod: a TMP1075 on the monitors' bus). Neither pMCU has a free
  pin for a fifth PWM; on the ECP5 PA15 (PPS_3V3, which the FPGA also has) could become TIM2 CH1, with a TLV9061, a
  BCP56, a 1 ohm sense and five 2512s.
- Every run of thermal agent 2's was one core (OMP/OPENBLAS/MKL threads 1) on the frozen
  build/placement_thermal_cover.json, with a PID file; all have ended.

**Results (build/thermal_timing/; each verified by direct solve, `verify_t2_*`):**

| run | layout | model searched | P2f / P3 / P4 worst (ps) | worst C | on the cover as built (h 4.30): P2f / P3 / P4 |
|---|---|---|---|---|---|
| smoke | descent from l3_rob, nominal only | h 4.79 | 2.16 / 3.86 / 0.83 (nominal) | 1.61 | - |
| **t2** | **#1, from smoke** | h 4.79, robust | **3.47 / 5.42 / 1.26** | 3.26 | **3.46 / 5.98 / 1.40: every target met** |
| t2 | #3, from l3b_rob | h 4.79, robust | 3.06 / 4.96 / 1.32 | 3.64 | 3.00 / 4.50 / 1.41 |
| t3 | from the accepted | h 4.30, robust, 0.05 W floor | 4.95 / 7.52 / 1.62 | 3.03 | - |
| sensors only | the accepted heaters, the four sensors moved | h 4.30, robust | 4.21 / 10.29 / 2.99 | 2.95 | the lever alone does not reach P3/P4 |
| (accepted) | pl_tap1 as placed | | | 2.75 nominal | 4.00 / 9.82 / 3.05 |

- **What the timing search did:** moved heater elements away from the two bottom-side chips the targets hang on (the
  delay chip U105 at (40, 123.5) and the monitor sampler U1403 at (49.8, 100.5)), so their lab-to-flight changes fell
  from +1.27 / +1.71 C to under +-1.1 C; and it let parts no path weighs swing more (detector B -3.1 C, attenuator B
  -2.3 C, flip-flop A -1.8 C on the hot day). Those move the level, not the time: the PE43711 at 0.0038 dB/C is about
  0.009 dB; the NB7V52M's swing has only a min/max bound.
- **Sensor placement alone** (the accepted heaters held, the four TMP117s free) does not help: P3 and P4 need the heat
  moved off U105 and U1403, not the loops re-pointed.
- **t2 #1 on the cover as built:** 6.97 W in prop wash (7.47 W at flight h +10 %, of 9 W), hottest part 84.7 C, every
  loop regulating from -4.6 to 39.8 C air (the accepted: -1.4 to 40.1 C); loop 4 at 0 W on the hot day (the
  accepted's loops 1 and 4 reach 0 W at flight h -10 %). Figure: docs/images/ecp5/thermal/t2_layout1_asbuilt.png.

## 10. Proposals (thermal agent 2)

### 10.1 Layouts: the pod's f953 kept; the ECP5 re-placed to t2 #1 (pl_tap4)

- **ECP5 until pl_tap4: pl_tap1's heaters and sensors as placed** (build/placement_thermal_cover.json; no move). On the cover as
  built with the lab fan: 2.75 C worst over the 35 parts (prop wash 1.31, hot day 2.75 C), 6.99 W in prop wash, every
  loop regulating from -1.4 to 40.1 C air within 9 W. **P2f 2.42 / 4.00 ps (gate 4.6: pass)**, P3 5.87 / 9.82 ps
  (target 7.0), P4 2.07 / 3.05 ps (target 1.5).
- **Pod: f953 as placed** (build/placement_thermal_cover.json; coordinator: keep). With 9 mm of roof foam as drawn
  (h 3.84) and the lab fan: 6.89 W in prop wash, 7.34 W at flight h +10 % (the 7.5 W cap never binds in the variants);
  loop 4 at 0 W on the hot day at flight h -10 %. **P2f 3.05 / 4.00 ps (pass)**, P3 4.46 / 6.48 ps (target 14.3);
  every loop regulating from -4.3 to 41.0 C air within 7.5 W, hottest part 81.2 C. The pod's search was stopped: f953
  already meets the gate and the target.
- **ECP5, the option the rule allows: t2 #1** improves P3 and P4 and P2f together on the cover as built (P2f 4.00 ->
  3.46, P3 9.82 -> 5.98, P4 3.05 -> 1.40 ps: every target met). Its cost: **all 24 heater elements move** (the strings
  153-160 mm, under the 160 mm rule) and U505 / U506 by 3.6 / 3.2 mm; detector B and attenuator B swing about 3 C.
  The coordinator's call: keep pl_tap1 (gate met, targets missed) or re-place to t2 #1 (the table below; the layout
  agents own the placement, and the drive resistors follow their BCP56s, thermal_layout.place_followers). **Adopted:
  pl_tap4, below.**

  **t2 #1** (build/thermal_timing/t2.json layout 1; heaters on B.Cu, sensors on F.Cu; board frame, mm):

  | ref | group | kind | x | y | rot | ref | group | kind | x | y | rot |
  |---|---|---|---:|---:|---:|---|---|---|---:|---:|---:|
  | R507 | 1 | 2512 | 72.0 | 34.0 | 90 | R529 | 3 | 2512 | 10.0 | 131.0 | 90 |
  | R508 | 1 | 2512 | 65.0 | 30.0 | 0 | R530 | 3 | 2512 | 9.0 | 117.0 | 90 |
  | R509 | 1 | 2512 | 65.0 | 49.0 | 90 | R531 | 3 | 2512 | 30.0 | 113.0 | 0 |
  | R510 | 1 | 2512 | 5.0 | 49.0 | 0 | R532 | 3 | 2512 | 43.0 | 104.0 | 0 |
  | R511 | 1 | 2512 | 17.0 | 39.0 | 90 | R533 | 3 | 2512 | 43.0 | 82.0 | 0 |
  | Q501 | 1 | BCP56 | 65.0 | 36.0 | 0 | Q503 | 3 | BCP56 | 25.0 | 134.0 | 0 |
  | R518 | 2 | 2512 | 52.0 | 130.0 | 90 | R543 | 4 | 2512 | 8.0 | 39.0 | 0 |
  | R519 | 2 | 2512 | 45.0 | 134.0 | 0 | R544 | 4 | 2512 | 6.0 | 44.0 | 0 |
  | R520 | 2 | 2512 | 40.5 | 110.5 | 0 | R545 | 4 | 2512 | 11.0 | 64.0 | 90 |
  | R521 | 2 | 2512 | 41.0 | 48.0 | 90 | R546 | 4 | 2512 | 61.5 | 60.0 | 90 |
  | R522 | 2 | 2512 | 40.0 | 37.0 | 90 | R547 | 4 | 2512 | 54.5 | 56.0 | 0 |
  | Q502 | 2 | BCP56 | 72.0 | 121.0 | 0 | Q504 | 4 | BCP56 | 15.0 | 47.0 | 0 |

  Sensors (TMP117, F.Cu): U505 (75.0, 29.0), U506 (51.0, 127.0), U507 (10.0, 112.0), U508 (3.0, 37.0); the accepted
  has U505 at (77, 32), U506 at (48, 128), U507 and U508 where t2 #1 has them. If it is adopted, the gains are
  re-derived from its file (heater_design.py) and the firmware tests rerun.

- **ECP5: t2 #1 as placed, build/pl_tap4.json** (thermal agent 3's check). The layout helper's
  build/la7/heat/make_pl_tap4.py: pl_tap3 plus t2 #1's moves.
  - Q501 nudged +0.5 mm and R507 +0.25 mm in x, clear of the newer bottom parts.
  - The drive resistors R505/R515/R526/R527/R541 follow their BCP56s, and C510/C511 their sensors.
  - Frozen for the model as build/placement_thermal_tap4.json (md5 509b8e70...).
- **On the cover as built with the lab fan** (`THERMAL_PLACEMENT=build/placement_thermal_tap4.json
  sim/thermal_timing.py --show placed --cap-total 9.0`, build/thermal3/tap4_timing.json):
  - **P2f 2.07 / 3.49 ps (gate 4.6: pass)**;
  - **P3 3.19 / 6.07 ps (target 7.0: met)**;
  - **P4 0.38 / 1.41 ps (target 1.5: met)**;
  - P1 4.42 / 7.43 ps and P2 5.01 / 6.90 ps (reported).
  - Within 0.1 ps of t2 #1 on pl_tap1's other parts (3.46 / 5.98 / 1.40).
  - The delay chip's and the monitor sampler's prop-wash change: U105 +1.3 -> -0.2 C, U1403 +1.7 -> +0.3 C.
- **Power:** 6.96 W in prop wash, 7.46 W at flight h +10 % (of 9 W). Every loop regulates from -5.2 to 39.8 C air.
  - Loop 4 is at 0 W on the hot day; at flight h -10 % so are loops 1 and 3.
  - The closed loop holds the hot day within 0.1 C. F1301 and U1413 read as on pl_tap1 (29.3 / 7.5 / 47.1 C).
- **Temperatures:** 3.04 C worst over the 35 parts (prop wash 1.44, hot day 3.04 C).
  - The hottest part is the PLL: 84.7 C on the hot day, and 85.5 C in the lab at lab h -25 %.
  - t2 #1 itself gives the same 85.5 C there: it is the layout on h 4.30 (it was searched at 4.79), not the nudges.

### 10.2 The covers' foam

- **ECP5: as built** (roof 3 mm over 8.8 mm of air, floor 6 mm over 2.4 mm; flight h 4.30). Not the 3 mm floor
  (section 8.3).
- **Pod: roof foam 9 mm** (coordinator, decided: over 2.8 mm of air, cut round the cans and the tall parts; floor 6 mm
  over 2.0 mm as round eight; flight h 3.56 for the whole foam, lab still 2.74). 6 mm eased the budget (7.32 W at
  +10 %) but not under 7.2 W, and with the cap enforced (`thermal_timing.py --cap-total 7.2`: the groups scaled down
  together, as heater.c does) P2f became 4.96 ps, over the gate. Then trim at bring-up from the measured h (section 6).
- **The pod's foam as drawn (mech helper; thermal agent 3):** mech/foam_roof_9mm.dxf, cut 1.0 mm clear round the cans
  SH701/702 and SH801/802, the baluns T201/T301, J701/J801 and their nuts, the four roof MMCX test points and J403's
  port. mech/check_cover.py works the same 1-D stack in each 1 mm cell from the STLs (the cans' and jacks' metal tops at
  e 0.1): **flight h 3.84, lab still 2.88** (4.01 at e 0.9 everywhere). Of the 0.29 over 3.56: roof cut-outs +0.09,
  floor cut-outs +0.08, the ten capped ports +0.10, the parts' tops +0.02.
  - **f953 at 3.84** (`thermal_timing.py --show placed --zone-h 3.84,3.84 --cap-total CAP`, build/thermal3/):

    | flight h, total cap | prop wash nominal / +10 % (W) | P2f nominal / worst (ps) | P2f at flight h +10 % | P3 worst |
    |---|---|---|---|---|
    | 3.84, 7.2 W | 6.89 / 7.34, capped to 7.2 | 3.05 / **5.12 (fail)** | 5.12 | 6.48 |
    | **3.84, 7.5 W** | 6.89 / 7.34 | 3.05 / **4.00** | 3.29 | 6.48 |
    | 3.74 (foam-core caps), 7.5 W | 6.77 / 7.21 | 3.06 / 4.00 | 3.33 | 6.71 |
    | 3.74 (foam-core caps), 7.2 W | 6.77 / 7.21, 0.01 W short | 3.06 / 4.00 | 3.45 | 6.71 |
    | 4.01 (e 0.9 everywhere), 7.5 W | 7.09 / about 7.56, 0.06 W short | 3.00 / 4.00 | 3.91 | 6.12 |

    The worst P2f (4.00) is the lab zone h -25 % variant in prop wash, which no cap touches. Where the cap binds, every
    group is scaled down and the zone sags in common mode: about 1.3 ps of P2f for each 0.1 W short. **With 7.5 W the
    gate holds up to a nominal flight h of about 4.06** (4.04: P2f 4.35 ps, group 2 at its 2 W; 4.10: 5.21 ps).
  - **So the pod's HEATER_MAX is 7.5 W** (config.h HEATER_MAX_MW_DEFAULT and _LIMIT 7500; heater_design.py
    P_TOTAL_MAX 7.5). The 5 V at 7.5 W: 1.50 A of heater plus the pod's other 0.34 A (sim/budget.py) = **1.84 A** at
    5.0 V, 92 % of SYZYGY's 2 A a pod. The firmware turns mW into current at the measured 5 V, so the draw rises as the
    rail sags (1.92 A at 4.75 V); 2 A holds down to 4.52 V, and below that the groups' full scale (4 x 0.403 A) holds
    it to 1.95 A. The Brain-1's 5 V is 2.5 A shared with its USB +5V: 0.66 A left (nothing is planned on its USB). F401
    (section 7.1) allows 8.0 W in prop wash and governs from U515 21.8 C up. The DNA's max_5v_load is 1850 mA.
  - **Available margin, not fitted (coordinator: skip for now): foam-core caps** on the ten capped ports, about -0.10
    on h (3.74): prop wash at +10 % 7.34 -> 7.21 W, so 0.29 W in hand under 7.5 W instead of 0.16 W; P2f's worst is
    unchanged. At 7.2 W they alone would pass by 0.01 W. The mech helper's other levers: the floor cut by the 0.2 mm
    rule, -0.06 (not recommended: the BCP56s drive the heaters); a 6 + 3 mm laminate, -0.02.
  - Then trim at bring-up from the measured h (section 6).

### 10.3 Firmware

- **ECP5:** F1301's cap retuned to the 0437008.WR (config.h FUSE_IN_PART 437) and the live USB-attached cap (section
  7.3-7.4).
- **Gains re-derived on the cover's model** (firmware/tools/heater_design.py now reads build/thermal_layout_ecp5_cover.json
  and the pod's build/thermal_layout_revb_cover.json (9 mm as drawn, h 3.84, 7.5 W), written by `sim/thermal_layout.py --show placed --json`, which now
  records its model and frozen placement). The layouts are unchanged; the h moves the gains by about 1 %:

  | | Kp (mW/C), loops 1-4 | Ki (mW/(C s)) | was (single-h model) |
  |---|---|---|---|
  | ECP5 (t2 #1 as placed in pl_tap4, cover as built, lab fan) | 719.6, 773.7, 629.3, 628.7 | 11.92, 15.67, 11.10, 10.82 | Kp 882.1, 681.3, 651.7, 723.0 (pl_tap1's heaters on the cover: 892.6, 676.1, 648.8, 723.1) |
  | pod (9 mm roof foam as drawn, h 3.84, 7.5 W, lab fan) | 605.4, 603.7, 632.8, 301.2 | 12.61, 9.33, 10.73, 3.58 | Kp 600.8, 610.8, 633.2, 297.6 (h 3.56, 7.2 W: 613.9, 592.5, 632.1, 308.0) |

- The ECP5's gains moved with pl_tap4 (loop 1's Kp -19 %, loop 2's +14 %, loop 4's -13 %): its loops now sit 3-6 mm
  from their nearest heater (dead times 2.3-5.1 s).
- make gen, make check-gen, make test (thermal agent 3): ECP5 10,624 checks (one fewer: on the hot day loop 4 now
  idles at 0 W, so the "zone ok" check there is skipped), pod 16,241 checks (at 7.5 W), 0 failures; ARM builds
  31.5 kB and 29.7 kB. In prop wash a 10 C colder day cannot be held: the closed loop then holds 7.50 W in
  all, as test_heater.c expects.

### 10.4 The acceptance numbers

| | gate / targets (ps) | ECP5 pl_tap4 (t2 #1), cover as built | pod f953, 9 mm roof foam as drawn (h 3.84), 7.5 W |
|---|---|---|---|
| P2f, worst over the variants | **<= 4.6** | **3.49** (pl_tap1: 4.00) | **4.00** |
| P2f, nominal | | 2.07 | 3.05 |
| P3 (eye) | target 7.0 / 14.3 | 6.07 (nominal 3.19; pl_tap1 9.82) | 6.48 (nominal 4.46) |
| P4 (monitor) | target 1.5 | 1.41 (nominal 0.38; pl_tap1 3.05) | - |
| P1, P2 (reported) | 7.0, 6.8 | 7.43, 6.90 | 9.69, 9.24 |
| worst over the 35 parts, nominal (C) | (no longer a gate) | 3.04 (prop wash 1.44, hot day 3.04) | 2.58 (prop wash 2.19, hot day 2.58) |

## Coordinator decisions, 2026-11-26 (after thermal agent 3)

- **Pod:** HEATER_MAX 7.5 W, with 9 mm roof foam as drawn (flight h 3.84). P2f 4.00 ps worst; the gate holds to a
  nominal flight h of about 4.06. Foam-core caps are spare margin, not fitted.
- **ECP5:** t2 #1 heater layout adopted as pl_tap4 (P2f 3.49, P3 6.07, P4 1.41 ps worst). Gains re-derived from the
  frozen copy build/placement_thermal_tap4.json. If pl_tap4 changes, redo the gains by hand: check-gen won't flag it.
- **The ECP5 PLL corner case is accepted with a procedure bound.** The LMX2572 reaches 85.5 C (0.5 C over its 85 C
  rating) only in the lab case at lab h -25 %. The lab-fan procedure's check (lab heater power within ±15 % of the model)
  keeps the lab h well inside that corner. If the check shows lab heater power more than 15 % below the model (too little
  airflow), raise the fan speed before running.

## 11. ECP5: the 1.2 ohm strings, 3.0 W a group, opt-in (Layout agent 10's heater helper, 2026-11-27)

docs/STACK_8LAYER_PLAN.md section 3 item 17: on 8 layers loops 1-2 reached their 2.5 W limit in prop wash.

**The default is still five 1.5 ohm 2512s** (0.50 A, 2.5 W a group). The coordinator (2026-11-27, after 11.1-11.2):
the 1.2 ohm strings stay an option, not for release (their pass devices reach the 125 C limit in the hot-day bound,
11.3; that was the BCP56 and BSP295 on the single 125 C line. Section 15 gives the BUK98150-55A/CUF's figures for
both strings on the two-line gate). **Ruling (the coordinator, 2026-12-09; the pod repo's docs/review/DECISIONS.md
"The audit's phase 2"):** with the BUK98150-55A/CUF the 1.2 ohm strings are eligible on Tj grounds (115.8 C steady,
135.3 C in the fault bound, both inside the two-line gate); they stay out of release until the ECP5 resumes, and that
resume decides them against the power budget and the cold-end window they buy, with heater gains on the frozen
placement. The option is five FRC2512F1R20TS at up to
0.599 A (the divider 7.5 k), 3.0 W a group. One name selects it everywhere:
- `DRONECHIRP_HEATER=1r2` for gen/sch_heat.py (and sch_power.py's note), sim/thermal*.py and
  firmware/tools/heater_design.py;
- `DRONECHIRP_HEATER=1r2 make` / `make test` in firmware/, which defines HEATER_STRING_1R2 (config.h:
  HEATER_GROUP_MAX_MW 3000, HEATER_FS_MA_AT_3V3 599).
The 0.75 W sense resistor is fitted with either string.

**The heat moves as well as the limit.** A lower string resistance puts more of a group's power into its BCP56 and
1 ohm sense: the resistors take KR P^2, and KR falls from 0.30 to 0.24 per watt. So the timing gates move even where no
loop was at its limit. Worst case in ps, --show placed --zone-h 4.30,4.30, pl_tap18, wb_r1's bridges (files in
build/la10/heater/):

| case | P1 (7.0) | P2 (6.8) | P2f (4.6) | P3 (7.0) | P4 (1.5) | prop-wash heaters, W (nominal; worst variant) |
|---|---:|---:|---:|---:|---:|---|
| 8 layers, width, In4 0.3: 1.5 ohm, 2.5 W (before) | 5.73 | 4.77 | 2.38 | 4.57 | 1.23 | 7.99; 8.41 (loops 1-2 held) |
| the same, 1.5 ohm with a 3.0 W limit (Layout agent 9's what-if; not buildable at 5 V) | 5.64 | 4.77 | 1.93 | 3.38 | 1.23 | 8.02; 8.51 |
| the same, 1.2 ohm, 3.0 W (DRONECHIRP_HEATER=1r2) | **6.37** | 5.26 | **2.06** | **4.18** | **1.41** | 8.07; 8.58 (none held) |
| 8 layers, width, In4 0.5, body copper high: 1.2 ohm | 6.17 | 4.99 | 2.00 | 3.87 | 1.35 | 8.25; **8.76** |
| 6 layers: 1.5 ohm, 2.5 W (before) | 6.95 | 6.22 | 3.43 | 5.56 | 1.39 | 7.22; 7.72 |
| 6 layers: 1.2 ohm, 3.0 W | **7.77 (over)** | 6.65 | 3.49 | 6.75 | **1.68 (over)** | 7.27; 7.78 |

- On 8 layers every gate passes. P2f and P3 gain (-0.32 and -0.39 ps), and P1, P2 and P4 lose (+0.64, +0.49 and
  +0.18 ps). P4 is at 94 % of its budget. The worst cases moved to the lab zone h +25 % variant.
- On 6 layers (the fallback) no loop was at its limit, so the only change is the split. P1 and P4 then fail. A
  6-layer board would keep the 1.5 ohm strings.
- The total stays under P17's 9 W cap: at most 8.76 W in prop wash (flight zone h +10 %), and no group above 2.71 W.
- A 1.3 ohm string (6.5 ohm) falls between the two: on 8 layers P1 6.22, P3 3.85, P4 1.30 ps. It leaves the BCP56
  only 0.5 V at 0.6 A, against 0.8 V with 1.2 ohm.
- **The gains on the frozen placement (2026-12-18, the resume).** firmware/tools/heater_design.py derives both strings
  from the frozen 8-layer placement (hardware/placement.json) on the cover's model, in the routing record's thermal
  environment (8 layers, the bridges as measured on wb_r1 read "width", In4 0.3 on the centre bridge;
  docs/HANDOFF_ROUTING.md 17.3). build/thermal_layout_ecp5_frozen.json and _frozen_1r2.json record that environment,
  and the script applies it, or stops if the caller's differs. 1.5 ohm: Kp 877.6, 420.7, 646.9 and 673.1 mW/C, Ki
  18.85, 4.77, 11.99 and 12.24 mW/(C s). 1.2 ohm: Kp 817.5, 407.5, 663.4 and 671.4. pl_tap4's on 6 layers were
  719.3, 773.6, 628.5 and 628.6, and 637.6, 742.2, 644.2 and 625.1.
  - Loop 2's sensor is 11.1 mm from its nearest heater element (12.0 s of dead time, against 1.6-3.8 s for the
    others), so its Kp is about half the others'.
  - The hot day overshoots 0.42 C on warm-up (0.16 C on pl_tap4).
  - Prop wash no longer holds a further 10 C drop with either string: its four groups would need more than the 9 W.
  - The 1.5 ohm strings stay (the pod's DECISIONS, 2026-12-18): the 1.2 ohm strings take P1 over its budget on the
    frozen placement (7.06 ps against 7.0).
- **The parts** (JLC stock as fetched 2026-11-27 15:13-15:22). The heater element is FRC2512F1R20TS (FOJAN, LCSC
  C2960682), the 1.5 ohm's family: 1 W, +-1 %, 200 ppm/C, 3,451 in stock (the board takes 20). It runs at 0.43 W, 49 %
  of the 0.88 W left at 80 C if the usual 70-155 C derating applies (docs/TO_FETCH.md asks for the curve). The 1 ohm
  sense dissipates 0.36 W at 0.6 A, so it is now a 0.75 W 1206 (approved, both strings) on the same footprint: CRCW12061R00FKEAHP (Vishay,
  C844653, 63,417 in stock), 55 % of its 0.66 W at 80 C. The 0.5 W part would have been at 82 %.

### 11.1 The BCP56's junction, both strings

A linear current sink puts the most heat into its transistor at I* = V / (2 R), R being the string plus the 1 ohm
sense: V^2 / (4 R). At 5.0 V that is **0.735 W at 0.294 A with 1.5 ohm (R 8.5 ohm), and 0.893 W at 0.357 A with
1.2 ohm (R 7 ohm)**. At 5.25 V (the buck's top) it is 0.81 W and 0.98 W.

**Method.** Tj = the board under the transistor + P x theta.
- **The board under it** comes from sim/thermal_layout.py's plate: 8 layers, width step, In4 0.3, wb_r1's bridges,
  pl_tap18, zone h 4.30, the max over its 5 x 5 mm Q patch. Two operating points are taken:
  - steady: each case's solved powers;
  - a bound: one group held at I* on the hot day, the others as solved. A closed loop can't sit there, so this is
    conservative.
- **theta** is Rth(j-sp) plus the board's path from the tab into the planes:
  - Rth(j-sp) is 16 K/W (Nexperia BCP56 rev 9, Table 7; datasheets/BCP56_BCX56_BC56PA_Nexperia_rev9.pdf). The
    fitted second source (hongjiacheng, C41375109) has no datasheet here: docs/TO_FETCH.md.
  - **The copper as routed** comes from build/trials/la10_p0, the first 8-layer build on pl_tap18. Each Q50x has only
    its footprint on the collector net: the 2 x 3.8 mm tab, the pin, and one 0.6 x 6.3 mm track on B.Cu. There is no
    pour and no via.
  - Its heat crosses 0.2104 mm of 7628 to In6 (GND). A three-sheet model puts the tab 87 K/W above the plate patch
    the thermal model sees, at k(FR4) 0.3 W/(m K). It is 54 K/W at k 0.54, which also stands in for the fringing
    the model leaves out. The model is B.Cu where the copper is, In6, the other planes lumped, at 0.1 mm
    (build/la10/heater/: bcp_local.py's output).

| BCP56 Tj (C), 8 layers | theta (K/W) | 1.5 ohm, steady worst | 1.5 ohm, group at I* on the hot day | 1.2 ohm, steady worst | 1.2 ohm, group at I* on the hot day |
|---|---:|---:|---:|---:|---:|
| as routed (tab only) | 103 (70) | **145 (123)** | **165 (141)** | **162 (135)** | **186 (157)** |
| 10 x 10 mm collector pour on B.Cu | 38.5 (32.5) | 102 (98) | 118 (113) | 109 (104) | **128 (123)** |
| 16 x 14 mm pour | 35.4 (30.9) | 100 (97) | 115 (112) | 106 (103) | **126 (122)** |

- The first figure is at k 0.3 and the one in brackets at k 0.54.
- Every worst case is group 4 (Q504):
  - steady, prop wash: the board at 76.4 C with 0.67 W (1.5 ohm), or 77.3 C with 0.82 W (1.2 ohm);
  - the hot-day bound: the board at 89.5 C (1.5 ohm) or 94.0 C (1.2 ohm).
- **Both strings fail as routed. The 1.5 ohm one was already an open issue:** 123-145 C steady in prop wash, against
  the 125 C margin.
- **The fix is copper on the collector net,** a layout change for the layout agent. A B.Cu pour of about 10 x 10 mm
  on each Q50x's collector, the tab's net, brings the 1.5 ohm string to 102 C steady and 118 C in the bound.
  - For the 1.2 ohm string the steady case passes (109 C). The hot-day bound is 123-128 C, at the limit.
  - A bigger pour gains little (16 x 14 mm: 126 C). Past about 10 x 10 mm the limit is In6's thin copper and the
    core under it. More would need collector-net islands on In5 stitched to the pour, or a larger package.
- The BSP295 of 11.2 has the same SOT-223 tab: Rth(j-s) 15 K/W typical, 25 K/W max. It needs the same pour, and at
  the max figure it runs about 8 C hotter.

### 11.2 The base drive, both strings

U501 (TLV9064) runs from +3V3 and drives each BCP56 base through 100 ohm. At hFE 25 the base takes 24 mA (0.60 A)
or 20 mA (0.50 A).

**What the base needs.** The op-amp output must reach the sense drop + Vbe + Ib (R_B + 5 ohm r_b).
- Vbe: 1.0 V max at 0.5 A and 25 C (Nexperia Table 8). Fig 17 puts the cold end about 0.1 V higher.
- With 100 ohm that is 0.6 + 1.05 + 2.5 = **4.2 V (1.2 ohm), or 0.5 + 1.0 + 2.1 = 3.6 V (1.5 ohm)**. Both are above
  the 3.3 V rail, so **both fail as built.**

**What the op-amp can give.**
- TI's Fig 6-10 is only at ±2.75 V. At 24 mA it drops 0.3-0.45 V from the rail (25-125 C).
- Fig 6-29: the sourcing short-circuit limit is 38 mA at 125 C (5 V).
- On 3.3 V the output stage has less drive. I estimate 0.6-0.9 V of drop at 24 mA, so about 2.4-2.6 V is available
  (an estimate: TI gives no 3.3 V curve).

**The options:**
- **A. BCP56 kept, R_B 100 -> 22 ohm.** It needs 2.3 V (1.2 ohm) or 2.0 V (1.5 ohm): 0.1-0.4 V of margin.
  - The phase margin falls from 58-72 deg to 42-68 deg (below).
  - One TLV9064 then sources up to 4 x 24 mA.
  - hFE 25 is not the worst case. Nexperia's typical hFE at -55 C is about half its 25 C value (Fig 15), and at
    Vce 0.8 V the device is near quasi-saturation (Fig 16: about 10 mA of base for 0.6 A typical). A cold start
    could then need 40-60 mA, past the op-amp's limit.
  - If the drive falls short, the firmware's heater-fault check (40 mA + 10 % for 3 s) turns that group off.
  - Marginal.
- **B. U501 from +5V_HEAT instead of +3V3** (4.75-5.5 V, within the TLV9064's 5.5 V; the inputs stay at 0-0.6 V).
  - About 4.3-4.5 V is available at 24 mA. That passes hFE 25 with R_B 47 ohm (2.9 V needed) and a 50 deg or better
    phase margin.
  - It is one pin and its decoupler in the schematic, plus a new supply route to U501 in the layout.
- **C. Proposed: a logic-level N-MOSFET** on the same footprint.
  - SOT-223 pin 1 G, 2 and the tab D, 3 S match the BCP56's B, C, E.
  - The part: **Infineon BSP295H6327, LCSC C152410, 431 in stock 2026-11-27 16:23, $0.66**
    (datasheets/BSP295_Infineon_rev2.3.pdf). 60 V, Vgs(th) 0.8 / 1.1 / 1.8 V at 400 uA, Rds(on) 0.39 / 0.5 ohm at
    4.5 V, gfs 0.8 min / 1.7 typ S, Ciss 295 pF, Crss 45 pF, Rth(j-s) 15 / 25 K/W.
  - It is SIPMOS (planar). Its DC SOA is a straight 1.8 W line at 25 C, which covers 0.89 W at 2.5 V and 0.36 A;
    the Tj of 11.1 then governs.
  - No gate current, so cold hFE no longer matters.
  - But Fig 7 puts 0.6 A at about 2.45 V of Vgs typical, about 3.15 V at the max threshold (and 3.25 V cold). With
    the 0.6 V sense, the gate needs **3.85 V: it fails on the 3.3 V op-amp and needs option B** (about 0.85 V of
    margin then).
  - 4 per board.

**The loop's stability** (build/la10/heater/loop_pm.txt).
- **The model:** small-signal nodal, the loop broken at the op-amp's gain stage.
  - TLV9064: 115 dB, a 10 MHz GBW, a second pole at 15 MHz (55 deg as a follower, as the data sheet gives), and
    100 ohm of open-loop output resistance (data sheet).
  - The existing 1 nF from the output to the inverting input, and 1 k from the sense node.
  - BCP56: hybrid-pi with gm = Ic/VT at 65 C, beta 25-100, fT 50-130 MHz, Cmu 20 pF.
  - BSP295: gm 0.1-1.0 S from Fig 8; Cgs/Cgd 250/45 to 400/120 pF.
  - The string as the AC load; 10 mA to 0.6 A.
- **Phase margins** (none peaks in the set point's response, which is -3 dB at 14 kHz to 0.3 MHz):

| Pass device | Gate / base resistor | Phase margin |
|---|---|---|
| BCP56 | 100 ohm (as built) | 58-72 deg |
| BCP56 | 47 ohm | 50-72 deg |
| BCP56 | 22 ohm | 42-68 deg |
| BCP56 | 10 ohm | 38-64 deg |
| BSP295 | 100 ohm | 53-62 deg |
| BSP295 | 22 ohm | 32-34 deg (too low) |

- So a MOSFET keeps its 100 ohm gate resistor.

**Recommendation** (the coordinator decides):
1. Collector pours of about 10 x 10 mm on B.Cu under each Q50x. Both strings need them.
2. U501 on +5V_HEAT.
3. Then either the BCP56 with R_B 47 ohm, or the BSP295 with R_G 100 ohm.
   - The MOSFET is the robust one: no hFE, so a cold start is not at risk.
   - The BCP56 is the smaller change.
4. With 1 and 2 the 1.2 ohm string's only open point is the hot-day bound (123-128 C). Its steady worst is 109 C.

### 11.3 The coordinator's decisions, and the BSP295 on +5V_HEAT (round 3)

The decisions:
- the B.Cu drain (collector) pours, about 10 x 10 mm under each Q50x, planned in gen/ before routing (the layout agent);
- the 1.5 ohm strings stay the default;
- the pass device becomes option C plus B: the BSP295H6327 on the BCP56's footprint, its gate resistor kept, and U501
  (TLV9064) on +5V_HEAT;
- a standing Tj gate.

**The four checks:**

1. **DC SOA at the worst linear point.**
   - The point is I* = V/2R: Vds 2.5 V, at 0.294 A with 1.5 ohm (0.735 W) or 0.357 A with 1.2 ohm (0.893 W).
   - The BSP295's DC SOA (rev 2.3 Fig 3) is one straight constant-power line, 1.8 W at Ta 25 C. It is planar
     SIPMOS: no steeper segment at higher Vds for thermal instability, and 2.5 V is far below 60 V. At 2.5 V it
     allows 0.72 A at 25 C.
   - Hot, the DC limit is thermal: P_max = (150 C - the board under it) / theta. With the gate's theta of 40.9 K/W
     (below) at the hot-day bound's board, 89.5 C or 94.0 C, P_max is 1.48 W (1.5 ohm) or 1.37 W (1.2 ohm), against
     0.735 W and 0.893 W.
   - The binding limit is the 125 C one (the gate).
2. **Vth's spread and tempco against the 5 V swing.**
   - Fig 10 (1 mA): Vth typ 1.45 V at 25 C, 98 % 1.78 V; the tempco is about -3 mV/K (98 %: 1.95 V at -40 C, 1.45 V at
     125 C). The table gives 0.8 / 1.1 / 1.8 V at 400 uA.
   - The transconductance's floor: Rds(on) of 0.5 ohm max at Vgs 4.5 V and 1.8 A means K >= 1.8 / (4.5 - 1.95)^2 =
     0.28 A/V^2 at the coldest worst Vth. At 125 C the mobility falls about 35 %.
   - So the worst Vgs at 0.60 A is 1.95 + 1.47 = 3.42 V cold, or 1.45 + 1.82 = 3.27 V hot. The gate needs **4.02 V**
     with the 0.6 V sense, or **3.79 V** at 0.50 A.
   - The TLV9064 on +5V_HEAT swings to about 20 mV of its rail into a gate (no DC load). That is 4.73 V on the drone
     (the heater buck, 4.75 V at least): margins of 0.71 V (1.2 ohm) and 0.94 V (1.5 ohm).
     - **Corrected 2026-12-01 (Schematic agent 2):** +5V_HEAT's real minimum on the drone is 4.67 V, not 4.75 V (the
       buck's 4.872 V less 105 mohm at 1.93 A; copper not included). That takes 0.08 V off each margin here.
   - On USB alone (+5V_HEAT down to 4.10 V, the pin audit's range) the margins are 0.06 V and 0.29 V.
   - The coordinator (2026-11-27, accepting round 3): the 0.29 V USB-only margin with the 1.5 ohm release strings is
     acceptable: USB-alone heater power is capped and is the bench case only. R_G 220 ohm is the decision (50.4 deg
     minimum phase margin against 40.2 at 100 ohm). The 1.5 ohm strings are the release set.
   - Off: Vth's 2 % floor is 0.4 V at 150 C, against an output low of about 20 mV.
3. **The loop's phase margin over temperature** (build/la10/heater/loop_pm_fet.txt, loop_pm_cmp.txt). The nodal
   model of 11.2 over 3,240 corners:
   - the op-amp's GBW 7-13 MHz, its second pole at 1.0, 1.43 (the data sheet's 55 deg) or 2.0 x the GBW, and Zo
     70-150 ohm;
   - the BSP295's gm 0.02-1.8 S (1 mA to 0.6 A, hot and cold), Cgs 150-400 pF and Cgd 50-800 pF (Fig 11 at Vds
     0.75-5 V);
   - the string 6 or 7.5 ohm.
   - The minimum phase margins, at the op-amp's own follower margin of 45 / 55 (typical) / 63 deg:

     | Pass device | Resistor | 45° op-amp | 55° op-amp (typical) | 63° op-amp |
     |---|---|---|---|---|
     | BCP56 (as built) | 100 ohm | 49.7° | 56.0° | 60.9° |
     | BSP295 | 100 ohm | 40.2° | 46.9° | 52.0° |
     | BSP295 | 220 ohm | 50.4° | 57.5° | 63.0° |

   - **Peaking (corrected 2026-12-01, from Schematic agent 2's rerun of this sweep; computed, not measured):** the
     "no corner peaks, at most 0.03 dB" first written here holds for 100 ohm, not for the 220 ohm fitted.
     build/sa2_item6/nodal_corners.txt, by nodal_corners.py, over the same 3,240 corners:

     | Gate resistor | Worst peaking of the set point's response | Minimum phase margin at the op-amp's 45° / 55° / 63° |
     |---|---:|---|
     | 220 ohm (fitted) | 1.27 dB (gm 1.8 S, Cgs 400 pF, Cgd 800 pF) | 50.3° / 57.3° / 62.9° |
     | 150 ohm | 0.53 dB | 45.4° / 52.3° / 57.7° |
     | 100 ohm | 0.03 dB | 38.8° / 45.6° / 50.8° |

     So 220 ohm buys about 12° of phase margin over 100 ohm and costs up to 1.27 dB of peaking at the worst corner.
     The part and the 220 ohm stay (the coordinator, 2026-12-01).
   - **So the gate resistor is 220 ohm, not the decided 100**: it keeps the BCP56's margins.
     - It uses the board's existing 220 ohm 0402 (R 220 TF, C478868), so the BOM gains no line.
     - Its 220 ohm x about 600 pF is 0.13 us, which doesn't matter at the loop's tens of kHz.
     - The coordinator can revert it with one value in gen/sch_heat.py.
4. **The TLV9064's ranges on 5 V.**
   - Input common mode: (V-) - 0.1 to (V+) + 0.1 V (data sheet 6.10). Both inputs sit at 0-0.6 V: the set point
     through the 16.9 k / 1 uF ladder from the 74LVC1G08 (on +3V3), and the sense node through 1 k. That is far below
     the input pairs' crossover at (V+) - 1.4 V.
   - Output: 0.02-4.73 V against the 0-4.02 V the gate needs.
   - All four sections are the four heater loops, so every input and output is one of these. No 3.3 V-domain node is
     driven by U501.
   - HEATn_I to the pMCU's ADC is the sense node. The loop holds it at the set point, at most 0.6 V. A drain-source
     short gives at most 5 V / 7 ohm x 1 ohm = 0.71 V.
   - With +3V3 up and +5V_HEAT down, the set point's at most 0.6 V reaches an unpowered input through 33.8 k: under
     80 uA into the clamp, against the 10 mA limit.
   - There is no shutdown pin on the TLV9064 (non-S part), and no pMCU DAC feeds it.

**The change** (gen/sch_heat.py, gen/parts.py, gen/symbols.py, gen/library.py; ERC 0, pin audit PASS, net_check
212/212). It is a netlist change; references and footprints are unchanged.
- Q501-Q504: BCP56-16 (C41375109) -> BSP295H6327 (C152410), symbol Transistor_FET:Q_NMOS_GDS (1 G, 2 D, 3 S, the
  same pin places as Q_NPN_BCE's B, C, E).
- R504, R515, R526, R540: 100 ohm (C25076) -> 220 ohm (C478868).
- Nets renamed, pins unchanged: Net-(Q50n-B) -> Net-(Q50n-G) and Net-(Q50n-C) -> Net-(Q50n-D), n = 1-4.
- U501 pin 4 (V+) and C514 pin 1: +3V3 -> +5V_HEAT.
- The thermal model's heat split is the device's I (V - I R) either way, so the gains are unchanged (heater_design.py:
  only a header comment moved). make test passes both ways.

**The standing Tj gate** (sim/thermal_passdev.py; sim/thermal_timing.py prints it after the paths as TJ lines).
**Superseded 2026-12-01:** the gate now has two lines, steady 125 C and the fault bound 150 C, both at 5.5 V, with the
BUK98150-55A/CUF in place of the BSP295 (section 15). The single 125 C line and the BSP295 figures below are the
record of 2026-11-27.
- theta = Rth(j-s) 25 K/W (the BSP295's maximum) + the tab's rise above the plate's patch through a drain pour.
- THERMAL_POUR=W,H[,DX,DY] mm sets the pour, default a 10 x 10 mm rectangle centred on the tab; `none` gives the
  pads alone.
- With the 10 x 10 mm pour, theta is 15.9 K/W on 8 layers and 15.2 on 6.
- `--show placed --zone-h 4.30,4.30`, pl_tap18, wb_r1:

| Stack | String | Steady (C) | Hot-day bound (C) | Verdict |
|---|---|---:|---:|---|
| 8 layers (width, In4 0.3) | 1.5 ohm | 103.7 | 119.5 | ok |
| 8 layers (width, In4 0.3) | 1.2 ohm | 111.0 | **130.6** | over |
| 6 layers | 1.5 ohm | 105.0 | 124.6 | ok |
| 6 layers | 1.2 ohm | 112.5 | **136.4** | over |
| 8 layers, pads only | 1.5 ohm | **163.9** | **185.9** | over (la10_p0 as routed) |

- Every worst point is group 4 (Q504), except the 6-layer 1.2 ohm steady point, which is group 1.
- The gate evaluates both strings whatever DRONECHIRP_HEATER says.
- A pour offset 3.5 mm outward from the tab gives 20.7 K/W, and 123.1 C in the 1.5 ohm bound: the pour's place matters.


### 11.4 The loop in ngspice, against 11.2's and 11.3's nodal model (simulation agent S5, 2026-12-01)

`sim/spice/heater_loop_ecp5.cir`, run by `sim/spice/heater_loop_spice.py` through KiCad's libngspice (ngspice 45.2);
results in build/spice/heater_loop_spice_ecp5.json.

- **The models.** The op-amp is TI's own (the TLV9062 PSpice model rev E, the one TI publishes for the TLV906x family).
  The BSP295 is a **stand-in** written from its data sheet (`sim/spice/standin_models.lib`: Kp 0.85 A/V2, Vto 1.25 V,
  Cgs 250 pF, Cgd 45-500 pF, with 250 and 800 pF variants and a high-threshold one). Infineon's model is in
  docs/TO_FETCH.md.
- **The op-amp half agrees, and the nodal model is the cautious one.**

  | 24 points: 10 mA-0.50 A, four device variants, +5V_HEAT 4.75-5.5 V | ngspice | the nodal model at the same device point |
  |---|---|---|
  | crossover | 6.2-6.4 MHz | 6.0-6.2 MHz |
  | phase margin | **70.7-76.3 deg** | 62.8-68.9 deg |
  | gain margin | 15 dB | (none: two poles) |
  | peaking of the set point's response; overshoot of a 10 mV step | 0 dB; 0 % | 0 dB; 0 % |

  - ngspice has 6.2-7.9 deg more margin at every point. All of it is the op-amp: TI's model is 72.5 deg as a follower
    (9.5 MHz unity gain, 99 ohm output, taken with the signal on the inverting input as this loop uses it), where the
    nodal model assumes 55-60 deg.
  - With TI's gain and output impedance put into the nodal model, the two agree to 0.3 deg and 2 % in crossover. So
    the nodal model's topology is right, and 11.3's corner table (50.4 deg at worst with R_G 220 ohm) stands as the
    cautious figure.
- **Where they disagree: full scale is in the MOSFET's linear region.** At 0.50 A the string and sense take 4.25 V,
  which leaves 0.72 V across the BSP295 at 5.0 V and 0.47 V at 4.75 V. The nodal model has no output conductance, so
  it does not see this.

  | 0.50 A | VDS | set point's -3 dB: ngspice / nodal | 10 mV step, 10-90 %: ngspice / nodal | op-amp output needed |
  |---|---|---|---|---|
  | 5.5 V | 1.22 V | 131 / 147 kHz | 2.8 / 2.5 us | 2.83 V |
  | 5.0 V | 0.72 V | 20 / 90 kHz | 13.8 / 4.0 us | 2.93 V |
  | 4.75 V | 0.47 V | 7 / 56 kHz | 37.7 / 6.5 us | 3.24 V |
  | 4.75 V, the high-threshold variant (Vto 1.95 V, Kp 0.60) | 0.46 V | 4.6 kHz / - | 55 us / - | **4.49 V** |

  - The loop stays stable there (73.6-76.0 deg) and still regulates: the sense node reads the set point to 0.1 mV.
    It is only slower, and the set point's own filter is 10 Hz.
  - **The gate drive at the low supply is tighter than 11.3's check 2 found.** That check takes the square law
    (3.79 V at 0.50 A for the coldest, highest-threshold part). In the linear region the same part needs 4.49 V at
    4.75 V, against the 4.70-4.73 V the op-amp reaches there: about 0.2 V of margin, not 0.9 V. On the stand-in's
    numbers; Infineon's model would settle it. At 5.0 V the need is 3.97 V.
    - **Corrected 2026-12-01 (Schematic agent 2; build/sa2_item6/gate_margin.txt):** that stand-in had 1.07 ohm at
      4.5 V, twice the BSP295's data-sheet maximum. With a stand-in refitted to the data sheet, the worst part has
      0.63-1.11 V of gate margin at 4.67 V and 0.50 A with nominal resistors. With the string 2 % high and the sense
      1 % low at 100 C the limit is the headroom across the FET instead, and the loop falls under 1.5 % short of
      0.50 A.
- **The op-amp's output high level**, from TI's model (the data sheet has no curve at these supplies): 4.79 V at
  14.5 mA and 4.61 V at 25.6 mA on 5.0 V.

### 11.5 The groups at +5V_HEAT's drone minimum, and the BUK98150-55A/CUF (simulation agent S6, 2026-12-01)

sim/PATH_MODEL.md 11.17 has the method, sources and tables (sim/spice/heater_headroom.py, heater_pm.py; results in
DroneChirp-TXR build/s6/heater/). Computed, nothing measured.

- **11.4's corrected margin left out the trunk copper.** With it (39 mohm, build/pi/dc_ecp5_pwr7.json) the strings' top
  is 4.58-4.59 V at the buck's 4.872 V minimum. The worst BSP295 (pinned to both table maxima: VGS(th) 1.80 V at
  400 uA, RDS(on) 0.50 ohm at 4.5 V) then gives 0.488-0.491 A hot, short of headroom rather than gate drive (VGS about
  4.0 V); the ladder drawn for 0.500 A at 3.3 V caps the command at 0.491 A if +3V3 is 2 % low. As planned: 0.488-0.491
  A and 2.24-2.25 W a group.
- **Adopted (the coordinator, 2026-12-01, after the checks):** Q501-Q504 BUK98150-55A/CUF (C458219; Rth(j-sp) 15 K/W max);
  each ladder's R3 6.04 k -> 6.81 k (full scale 0.553 A at 3.3 V, 0.50 A down to +3V3 2.98 V), the firmware capping each
  group at 0.50 A. Then 0.500 A and 2.29 W a group at every corner (string 1.88-1.92, sense 0.25, FET 0.12-0.16 W), 9.16
  W for four against the 9 W firmware cap; no group can pass 2.29 W at this corner against its 2.5 W limit.
- **The checks:** the worst linear point (0.324 A at 2.75 V, 0.89 W at 5.5 V) is 3.3 x inside the DC SOA derated to Tsp
  about 104 C and 13 x below the ZTC point (4.2 A), electrothermal loop gain 0.23 in the die (stable); phase margin at
  R_G 220 ohm 72.4-76.4 deg in ngspice and 51.4 deg at worst in the nodal sweep (need 45); peaking at most 1.12 dB
  (ngspice) and 1.64 dB (nodal).

## 12. Level in the gate, the thermometers under the flip-flops, and pl_t1 (Thermal agents T1 and T2, 2026-12-01)

Plate model throughout; nothing here is measured. Files: build/thermal_t1/ (T1); the pod's build/thermal_t2/ (T2's
scripts, run on this board too).

**The level paths** (`sim/thermal_timing.py --level`; [SIMULATION_PLAN.md](SIMULATION_PLAN.md) 5, "Level in the thermal
gate"), lab to flight, worst over the cover's h variants:
- **Ls**, the flip-flop's swing at its sibling's coefficient with every other coefficient published: gated at 0.030 dB,
  target 0.013 dB;
- **LM**, the level monitor's own drift: target 0.0043 dB (10^-3 in power);
- **L**, the swing at its data-sheet bound: reported, not gated, until board 1 measures the swing's tempco;
- **Lc**, the swing corrected by a thermometer under each flip-flop: reported.

**As placed before (pl_tap19) Ls was 0.034 dB, a fail:** loop 2's prop-wash heat went into resistors at the far end,
and attenuator B moved 4-5 C.

**pl_t1, T1's re-rank** (eight moves: six 2512s and two TMP117s; build/la11/pl_t1.json, which goes into the placement
freeze), on 8 layers with the measured bridges (build/thermal_t1/la11_checks.txt):

| | P2f, ps (gate 4.6) | P3, ps (target 7.0) | P4, ps (target 1.5) | Ls, dB (gate 0.030; target 0.013) | LM, dB (target 0.0043) | L, dB | Lc, dB |
|---|---:|---:|---:|---:|---:|---:|---:|
| pl_t1, nominal / worst | 2.29 / 3.44 | 3.87 / 5.35 | 0.74 / 1.30 | 0.0151 (worst) | 0.0057 (worst) | 0.0856 | 0.0190 |

Prop-wash heaters at 65 C and 0 C air: [2.08, 1.57, 2.29, 1.82] = 7.75 W of the 9.0 W cap; loop 1 is off its limit.
LM misses its target by 0.0014 dB.

**The frozen placement** (hardware/placement.json, 19:58, md5 1459f0dd; ECP5 layout agent 12: pl_t1's heaters and loop
sensors unchanged, 24 decoupling capacitors, the slow ADC group, TH201/TH301, U412/U413, C534-C537 and the watchdog
added or moved) gives the same figures to the last digit: P2f 3.44 ps, P3 5.35, P4 1.30, Ls 0.0151 dB, LM 0.0057,
Lc 0.0222, Tj 108.6 / 124.3 C (the pod's build/thermal_t2/ecp5_frozen_gate.log). The SMA slot's two middle bridges,
moved 1 mm with J101 and J402, are live in gen/outline.py since 20:40; rerun with them and the step-8 placement
(netlist rp16, md5 1654c95a; ecp5_frozen2_gate.log): P2f 3.47 ps, P3 4.80, P4 1.22, Ls 0.0146 dB, LM 0.0056, Lc 0.0216,
Tj 108.6 / 124.3 C. Every path passes; no heater or sensor moves.

**Tolerance** (build/thermal_t1/tol_final2.log: each moved part shifted 1-3 mm in x and y):
- every moved 2512: +-3 mm (P2f 3.66 ps at most);
- U505 (74.0, 33.0): +-2 mm gives P2f 3.85 ps, +-3 mm 3.99;
- U506 (58.0, 119.0): +-2 mm gives P3 6.08 ps and LM 0.0066 dB (+-3 mm: 6.56 ps against the 7.0 target);
- U507 (11.0, 112.0): +-2 mm gives Ls 0.0168 dB (+-3 mm 0.0179).
Every part holds the gate at +-3 mm.

**A thermometer under each transmit flip-flop** (rp13 item 7: an 0402 NTC on the bottom, read by U412, the ADS112C04).
Directly under the chip it corrects the swing's drift to 0.005 dB or less, from 0.079 dB at the bound (channel A's chip
moves 2.01 C lab to flight). Its tracking error, lab to flight (ffspot_pl_t1.txt, la11_checks.txt):

| spot | channel A (U201) | channel B (U301) |
|---|---|---|
| under the centre | 0.00 C | 0.00 C |
| 1.16 mm west / east | 0.075 / 0.090 C; 0.076 / 0.094 C | 0.058 / 0.067 C; 0.052 / 0.060 C |
| 2 mm north / south (channel A) | 0.45 / 0.55 C; 0.36 / 0.45 C | |
| the bottom TMP117 site 0.8 mm off | 0.10 / 0.13 C | |
| the nearest top-side 0402 (4.1 mm) | 0.30 / 0.39 C | |

So: within 1.2 mm of the centre, east or west.

## 13. In time: warm-up, take-off, and the wait before a map (Thermal agent T1, 2026-12-01)

`sim/thermal_transient.py`: the plate with the board's heat capacity (4.0 kJ/m2 K, assumed), the cover's and the
carrier's lag (180 s, assumed), the firmware's PI loops and its cap. On pl_t1: build/thermal_t1/transient_pl_t1_t65,
_t68 and _t70.log. Hover to transit is taken as 30 % more outside convection (assumed).

**The wait before a map:** [CAMPAIGN.md](CAMPAIGN.md) 3 gives one table for both boards, the slower board's figures.
- On this board a take-off into 0 C air at 65 C brings the loops inside 0.2 C at 196 s, and the level within 10^-3 at
  36 s and within 10^-4 at 254 s.
- A take-off into 40 C air at 70 C: the loops at 188 s; 10^-3 at 154 s, 10^-4 at 300 s.
- At 70 C in 0 C air, a hover-to-transit change takes the heaters to the 9.0 W cap and the loops never settle (25 min
  run). That set point is outside the window for 0 C air; the rule puts the set point at 55 C there (section 14;
  T1's first rule, +58 C, said 58 C).

**"Ready to map"** (HEAT_STATE[3]): all four loops inside +-0.2 C for the whole window, no loop at a floor or limit, and
the heaters' total (averaged over 10 s) changed by under 30 mW over the last 120 s; grade 2 (3 x 10^-4) 18 mW over
180 s; grade 3 (10^-4) grade 2 held another 180 s. In every case modelled it marks the level within 10^-3 of its end.

**On the ground on a hot day,** in still 40 C air, no set point regulates: the zone's own parts hold it above any of
them with every heater at 0 W, and the loop sensors read up to 76 C. **Parked and powered in still air near 49 C or
above, a loop sensor reaches the 85 C over-temperature level with no heater on,** and the firmware mutes the outputs.
So: pre-condition with the props turning or a fan on the cover, keep the board shaded (sun on the cover is not
modelled), and do not park it powered in still hot air ([CAMPAIGN.md](CAMPAIGN.md) 4).

## 14. The set point per campaign (Thermal agent T1; DECISIONS A12; the low supply, Thermal agent T2; 2026-12-01)

`sim/thermal_window.py` finds, per convection state, the range of D = set point - air over which every loop regulates
(with headroom: each loop 0.05 W to 95 % of its group's limit, the total under 95 % of the cap).

**pl_t1** (build/thermal_t1/window_pl_t1.txt): in flight (hover and transit, h -10 % to +10 %) D 26.1-61.5 C; in the
lab with the fan (h -25 % to +25 %) D 28.1-58.2 C.

**The rule** (the coordinator, 2026-12-01, after the low-supply windows below; [CAMPAIGN.md](CAMPAIGN.md) 1-2 has the
tables):
- the pod's RC3 and the ECP5: set point = flight air + 55 C, held between 25 and 65 C; the pod's RC2.1: flight air +
  its own offset, +48 C until bring-up step 3.6 measures +5V under heater load, then the cold end at that +5V less
  2 C (+48 to +58 C); every board above 36 C air: flight air + 29 C, up to 70 C. T1's first rule was +58 C for both
  boards; at the supplies' low corners it left loops at their limit;
- the firmware takes 25.00-70.00 C; 70 C is set by the 85 C-rated passives with no dissipation of their own (the
  PE42540s, baluns, SAW filters);
- calibrate at the set point flown (0.10 C tolerance), cover on and the fan on the cover, in air 28.1-58.2 C below the
  set point. **A cold campaign needs a cold calibration:** at +55 C, below about -5 C of flight air a 22 C lab is too warm.

**The cold end against what each group can deliver** (build/thermal_t1/window_lowv.txt and the pod's
build/thermal_t2/window_ecp5.txt):

| each group's ceiling | flight D_max |
|---|---:|
| 2.5 W (as designed, 0.50 A at 5.0 V) | 61.5 C |
| 2.4 W | 59.3 C |
| 2.335 W (0.50 A at 4.67 V, +5V_HEAT's drone minimum) | 58.0 C |
| 2.29 W (Simulation agent S6: the BUK98150 and the raised full scale, at the low corner) | **57.0 C** |
| 2.25 W (S6: the BSP295 as first planned) | 56.2 C |
| 2.2 W | 55.2 C |
| 2.0 W | 51.3 C |

**At +5V_HEAT's low corner the cold end fell 1.0 C under T1's +58 C,** hence the +55 C rule (2.0 C of margin). "Loop at floor or limit" (HEAT_STATE[2]) shows it in
flight; the INA226 at 0x46 logs +5V_HEAT.

## 15. The pass devices' junctions: the two-line Tj gate, the fault in time, a shorted device (Thermal agents T1 and T2, 2026-12-01)

**The gate** (the coordinator, 2026-12-01; [SIMULATION_PLAN.md](SIMULATION_PLAN.md) 5), both lines at 5.5 V on
+5V_HEAT, as on the pod:
- **steady:** every flight and lab case, at the set points 58, 65 and 70 C, each device at its own share of its group's
  solved power: Tj <= 125 C;
- **fault bound:** one loop stuck at half supply (I* = V / 2 R_total), on the 40 C day at the 70 C set point, the other
  loops as solved: Tj < 150 C (the part's maximum), with the margin reported, and the time from the stuck gate to
  THERM_N falling with the junction's peak until then;
- Tj = the plate under the device's 5 x 5 mm patch + P x theta; theta = Rth(j-sp) + the drain pour's net path
  (`pour_theta()`);
- **placement rule:** each drain pour is 120 mm2 or more of compact B.Cu, planned before routing.

**The device:** the BUK98150-55A/CUF (Nexperia; SOT-223 on the BSP295's footprint; Rth(j-sp) 15 K/W max, Tj max
150 C), adopted with Simulation agent S6's set (section 11.5): the 1 ohm sense kept on this board, the ladders at full
scale with +3V3 at 3.0 V, the firmware capping each group at 0.50 A. Its worst linear point: 0.324 A, 0.890 W at 5.5 V.

**The standing gate** is sim/thermal_passdev.py, printed by sim/thermal_timing.py as its TJ lines (section 11.3's single
125 C line is superseded). On pl_t1 with 10 x 10 mm pours (theta 15 + 15.9 = 30.9 K/W), the nominal h:

| strings | steady (<= 125 C) | fault bound (< 150 C) | where |
|---|---:|---:|---|
| 1.5 ohm (the release set) | 108.1 C | 123.8 C (margin 26.2 C) | group 4: prop wash at 70 C; the hot day at 0.324 A |
| 1.2 ohm (option, not for release) | 115.8 C | 135.3 C (margin 14.7 C) | group 4 |

Worst over the cover's h variants (the pod's build/thermal_t2/tjpB_ecp5_t*.json, tj3.py): steady 108.6 C, fault
125.0 C; the net pour path allowed is 34-55 K/W by group.

**The fault in time** (the pod's build/thermal_t2/fault_bound2.py, MODE=half: sim/thermal_transient.py's heat capacity
and cover, the other loops under the firmware's PI; 40 C air, 70 C, flight h -10 %, 5.5 V, theta 30.9 K/W;
fb2_ecp5_half.json):

| group stuck | THERM_N falls (a loop sensor at 85 C) | junction's peak until then | if never cut (3600 s) |
|---|---|---:|---:|
| 1 | 150 s | 118.1 C | 119.4 C |
| 2 | never | 118.1 C | 118.1 C |
| 3 | never | 112.9 C | 112.9 C |
| 4 | 321 s | 121.6 C | 121.9 C |

- For groups 2 and 3 the zone never reaches 85 C, so the hardware cut-off never acts; the junction sits under 120 C.
- The firmware's stuck-loop trip (FG2: a loop's current over its command by more than 50 mA, or over its design current,
  for 2 s drops HEAT_ARM and latches a fault) cuts a stuck set line in about 2 s. It cannot cut a stuck op-amp output
  or a failed pass device.

**A shorted pass device** (MODE=short; fb2_ecp5_short.json): 0.647 A through the string and its sense at 5.5 V, nothing
in the device, THERM_N cannot stop it; the other loops off once THERM_N falls. Same day and set point.

| group shorted | THERM_N falls | hottest part (3600 s) | hottest 85 C-rated passive | parts over 85 C |
|---|---|---|---|---:|
| 1 | 24 s | GNSS sampler B 101.4 C | GNSS SAWs, lane 1, 98.7 C | 19 |
| 2 | 66 s | attenuator B 98.6 C | switch B2 95.9 C | 30 |
| 3 | 84 s | LMX2572 PLL 102.9 C | switch A2 97.3 C | 32 |
| 4 | 26 s | flip-flop A 105.3 C | balun A 100.2 C | 25 |

- The 85 C-rated parts with no dissipation of their own pass their rating by 10-15 C. A fuse cannot tell the short from
  full heat (1.3 times full scale).
- **Before netlist rp16, THERM_N could not shut the heater supply off** (the switch below, as drawn in rp16, does).
  The heater buck U1313 (LM76005) is enabled by BUCK5_PG, the
  main buck's power-good. The heater mux U1311 (TPS2121) has OV1 tied to ground, so with the buck off it would take
  USB's VBUS_S. The mux can serve as the switch: OV1 and OV2 above about 1.2 V turn both its inputs off, so driving them
  high while HEAT_ARM is low (which THERM_N already pulls) removes +5V_HEAT. The coordinator decides; the schematic
  agent checks the mux's thresholds.

**With the high-side switch** (adopted by the coordinator, 2026-12-01; Schematic agent 4 draws it, possibly as U1311's
OV pins): the same runs with +5V_HEAT removed 0.1 s after THERM_N falls (fb2_ecp5_short_sw.json), the hardware alone.
The 85 C-rated passives peak at 81.2-83.4 C and settle at 77-80 C; the dissipating parts peak at 87.2-91.8 C (the PLL,
the clock fanout) against their own ratings. FG2's stuck-loop trip sees a shorted device too (0.647 A is over the
design current) and opens it at 2 s: under 0.2 C. **So the switch brings every part back to its pre-fault
temperature.**
- **As drawn (Schematic agent 4, netlist rp16):** U1311's own OV pins are the switch. HEAT_OFF = NOT THERM_N (U1314,
  74LVC2G14) drives OV1 directly and OV2 through D1304, OR-ed with OV2's VBUS divider. OVx at or above 1.01-1.10 V turns
  that input off, both off gives a high-impedance output (no fall-back to VBUS_S), and turn-off is immediate. It acts on
  any TMP117 alert and whenever HEAT_ARM is low. There is no series element, so the cold end stays 57.0 C at 2.29 W a
  group, 2.0 C over the +55 C rule.

**Not covered by any line: a string bypassed** (a supply-to-drain short). The device then dissipates the whole group's
power under normal regulation, and nothing in operation sees it. It is an assembly fault: measure each string unpowered
at bring-up (drain to +5V_HEAT, the string alone: 7.5 ohm, within 5 %), and keep supply copper off the drain pours'
edges in layout.

## 16. The FPGA in still air (2026-12-24; computed, nothing measured)

A reviewer estimated that the commercial FPGA (junction 0 to 85 C) passes its limit in still air at about 30 C in the room.
`sim/thermal_fpga_still_air.py` is a second estimate: a plate with the digital half's typical loads, beside the zone at its 65 C.

| case | board under the FPGA | junction |
|---|---|---|
| 25 C room, still air (11 W/m2 K a side), typical loads | 71 C | 88 C (85-92 C for 13-9 W/m2 K) |
| the same, heaters off | 64 C | 81 C |
| the same, loads up by 35 % | 80 C | 103 C |
| the same, a fan on the digital half (35 W/m2 K) | 52 C | 69 C |
| -10 C air in flight | 28 C | 45 C |

- **Buy the industrial grade,** LFE5UM5G-45F-8BG381I (-40 to 100 C, same balls). It is what the board orders since 2026-12-25. The commercial part is over its limit on the
  bench at 25 C, and a winter start below 0 C is outside its grade too.
- **On the bench, blow on the digital half as well.** At the budget's maximum loads even the industrial part passes 100 C in
  still air. The first image reads the FPGA's own temperature sensor.
- The estimate leaves out the case-to-air path and takes one h for the whole half; +-10 K.
