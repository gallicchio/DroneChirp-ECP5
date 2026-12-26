# DroneChirp-ECP5: hand-off for the routing campaigns (2026-11-25, evening)

**The state (2026-12-25): routed to the end and in `hardware/`; every release gate passes, and a first release is made (not ordered).** The owner on 2026-12-25: "you should try to push
the DroneChirp-ECP5 through to completion and commit." It had been parked on 2026-12-22 (section 19.d), and taken up again on the evening of 2026-12-24 (section
19.e). What stands before an order is in [HANDOFF_WHY_NOT_ROUTED.md](HANDOFF_WHY_NOT_ROUTED.md).

*Section 19.9 is the state at the pause of 2026-12-01 and section 19.c the coordinator's notes of that time; sections 1-18 are the record of 2026-11-25 to 12-01, when the board had 6 layers. (Added by
the consistency audit, 2026-12-09.)*

The board agent who took phase 2 through placement and thermal stops here, as the coordinator decided. A fresh board
agent takes the routing campaigns through DRC 0, the as-laid row check and the release.

Read in this order:
- this file;
- docs/LAYOUT.md (the floorplan, the BGA, the RF differences, Thermal, the X4 fork review, mass);
- the "Board agent" entries in CLAUDE_CODE_CHAT.md (everything that changed, in order);
- PLAN.md;
- docs/PARITY.md.

## 1. Where things stand

| Stage | State |
|---|---|
| Schematic | Eleven sheets, about 1,320 parts. **ERC 0**, pin audit PASS, **net_check 204/204 paths, 0 problems**, **doc_check 0 stale**, **parity PASS**. `python3 build.py` runs all of them |
| Pin plan | 153 signals (build/fpga_pins.json), LPF 120 ports. REF_MON is LVDS like P2C_CLK. The delay word left the FPGA (section 4) |
| Placement | gen/placement.py, with gen/place_digital.py (the digital region) and gen/heaters_ecp5.py (the heaters) hooked in. The RF block is final; its four walled-in clock pins were fixed by plan. A digital-region helper re-laid the series-resistor rows: single, staggered, 2.6 mm apart, nothing under them. Pads with no fan-out room went from 60 to 4. **build/placement.json of 19:32:42 (md5 af9cad845b936fd74d712c503d1a7dde, = build/dig_t10.json)** is the one to route: 1,322 parts, 0 overlaps, 0 parked, 50 BGA caps on via pairs, U107 in |
| Thermal | **Final and accepted** (section 5). Don't move the heaters, the BCP56s, the four TMP117 loop sensors or U1403 without rerunning it |
| Routing | (2026-12-19) rp18 plus the E12+E13 placement batch: the best seed (s6) leaves 103 nets / 154 links in pieces, with route_drc_gate 0 (the end of this file). The first diagnostic campaign, on an older placement, left 178 nets (section 3) |
| DRC | Not started (the board is unrouted) |
| As-laid rows | Not started (needs the routed board) |
| Release | Not started. The footprint check already passes on a draft BOM |

## 2. Rules the next agent must keep

- **Cores:** at most 14 in all for this board (the routing helper has run with 12). Another agent routes the pod and
  needs at least 16. Use OMP_NUM_THREADS=1 for every Python job that isn't a router seed.
- **Processes:** never find or kill processes with `pgrep -f` / `pkill -f` patterns or by scanning /proc; stop a
  background task by its task id.
- **Commits:** none, unless the coordinator says so.
- **The pod:** nothing under ~/pcbs/DroneChirp-TXR is to be modified, except shared files through
  `tools/parity_check.py --push PATH`, and only after `--diff PATH` shows nothing to lose.
- **Log:** everything you change goes in CLAUDE_CODE_CHAT.md under a "Board agent" heading.
- **Housekeeping:** vendor PDFs go in git-ignored datasheets/; relative paths in scripts; never put the owner's
  name, organisation or project in a web search.
- **Images:** every figure goes in docs/images/ecp5/ and is named in the reply.
- **The placement gate (the pod's rule, tools/pcb_check.py, shared):**
  1. build the board with its planned copper only: `python3 gen/board.py --planned`;
  2. check it: `python3 tools/pcb_check.py --placement`;
  3. start a campaign only when it exits 0.

  Unconnected items and dangling track ends are expected and not counted. Every other DRC item is a placement or plan
  fault: parts on planned lines, pads over the edge or the slots. `--board PATH` checks a scratch copy.
- **In2 RF reference (the pod's rule, tools/launch_check.py --in2, shared; a release gate):** every 50 ohm In2 segment
  (rf_lines.IN2_W = 0.22 mm) needs In3's GND fill directly under it, out to w/2 + 3w each side.
  - gen/board.py pours GND on In3.
  - The router must keep In3 tracks 1.07 mm from these lines and other nets' vias 1.2 mm from them. The routing
    helper's code already does.
  - Lines on this board:
    - the GNSS outer-entry and inter-can crossings, G0_D/G1_D, G1_MQ;
    - Q2's first In2 stretch;
    - CLK_SM's leg;
    - SM_D (the PE42540's RFC to U1403);
    - anything the router lays at 0.22 mm on In2.
  - If a line can't have In3 GND, recompute its width for the reference it has (sim/rf_lines.py) and tell the
    coordinator.
- **Release gates:**
  - DRC 0, silk included;
  - ERC 0;
  - `python3 tools/net_check.py`;
  - `python3 tools/doc_check.py`;
  - `python3 tools/parity_check.py`;
  - `python3 tools/launch_check.py --in2`, then `python3 tools/launch_check.py` in gerber mode after
    mfg/make_release.py.

## 3. Routing: what the first campaign showed

**Setup.** Eight seeds on the 18:08 placement. It predates the final heaters, the re-laid rows and the delay word's
move. The best seed (1) is installed as hardware/DroneChirp-ECP5.kicad_pcb, with build/route_report.json and
build/route_seed1_c.log.

**Result.**
- 178 nets in pieces: 11,602 tracks, 3,009 vias, 58 minutes a seed.
- The first pass decides it: repair took back 0-2 nets a seed in 2 x 600 s.
- The crowded-pad vias (seeds 1-4) helped a little: 180-184 against 185-189.

**Where the 178 were:**
- **94 in the digital region:**
  - the eMMC's data, CMD and CLK on both sides of its series rows;
  - SDRAM A0-A2/A5/A6/A10/A12, CLK and 5 DQ;
  - the PHY's RGMII;
  - F9P I2C and READY, JTAG, CFG, LEDs, TELEM;
  - some FPGA rails; VBUS/VBUS_S, VIN_F.

  The re-laid rows address the series-row pockets. Rerun and see.
- **41 crossing the cold slot:**
  - the delay word (14, gone now: section 4);
  - the pMCU and sensor I2C;
  - PPS, MON_SEL, RX_SEL, TX_EN, GNSS_EN, REF_MON, RX2_N;
  - +3V3, +5V.

  They share the centre bridge (x 30-50) with the SerDes and REFCLK pairs.
- **43 in the RF block:**
  - the delay chip's old resistor rows (gone);
  - the heater op-amp U501's inputs;
  - G1_*;
  - the ADC lines;
  - the +2V5_CML, +2V5_SMP and +3V3_RF rails.

**DRC on that board: 293 items.**
- 261 unconnected.
- 26 silk.
- 2 edge: R541. The final heaters moved it.
- 2 dangling.
- 1 clearance: a planned D301-A1 RF track 0.135 mm from a telemetry pad near (66, 137-144).
- 1 hole-to-hole: two HEAT3_I vias at (49.6, 118).

launch_check --in2 failed 7 times on it; it predates the router's keep-outs.

No detours of 50 mm or more. CLK_SM runs 64-66 mm for a 39 mm span. The RF helper notes that CLK+ (U102 to U103) is
about 1.2 mm longer than CLK- now that AP is planned, so tune.py must meander it.

**The coordinator's rule on the centre bridge:** don't widen it unless the next campaign still fails there. If you
widen it (gen/outline.COLD_BRIDGES), rerun the thermal check (section 5) and report what it costs.

**Since then (seed 1, the routing helper's current code, nets in pieces after the first pass):**

| Placement | Digital | Crossing |
|---|---:|---:|
| 18:21 | 105 | 32 |
| dig_t4 | 90 | 29 |

28 nets were fixed and 13 newly failed. dig_t7 and dig_t10, the final placement, come later; see below.

**The digital-region helper's changes** (gen/place_digital.py; gen/placement.py untouched by it):
- **Escape-end zones.** The FPGA's W, N and E escape-end zones (7.9 to 13.5 mm out across each face) and the eMMC's
  south and east zones are now empty on both sides (`end_zones()`, `emmc_zones()`, `EXIT_ZONE` 4 mm). The ring
  capacitors use only the south rows and the corners.
- **Resistor rows.** All series and pull-up rows are single and upright, at least 2.6 mm apart, staggered, with
  nothing under them (`rows()`). Every pad has room for a via straight off its end. Digital pads with no via room went
  from 60 to 3: R1320 and R1341's two pads.
- **Moved parts:**
  - eMMC rows: R1515-R1525 on top at x 16.7-22.2, y -17.6/-15.0; R1526-R1532 one row underneath at y -21.4.
  - The SW block underneath (P2C/REF_MON terminations, config, flash and JTAG pull-ups, F9P pull-ups).
  - SD series rows: on top at x 31.6-34.6.
  - FTDI rows: JTAG/config underneath at y -66.6; UART under the SDRAM's north end.
  - SDRAM decoupling, X1001 and its parts, and the IMU: under the SDRAM's body.
  - PHY: moved 2 mm east, its RX resistors 2.6 mm from the pins.
  - `FAN_KEEP`: rule-placed parts stay 3 mm from the SDRAM's and the PHY's pin rows.
- **Router fixes it found** (now in the routing helper's code): exit_fans fans the inner layers first, because F.Cu's
  via rows had walled in every inner escape end. Fan sides are now taken from a pad's long axis; the SDRAM's 24
  corner pins had got no fan-out.

**What still blocks the digital region (the helper's ideas):**
1. **The FPGA's escape ends:** about 78 get a via, now blocked only by other layers' fan copper. Give each layer its
   own depth band in exit_fans, and let F.Cu ends continue on F.Cu with no via. A bank-6 pin swap could also thin the W
   face, since the 14 DLY balls are free now.
2. **The SDRAM:** the ball order crosses its pins. DQ0-7 on its west side go to exits at x 42-44, CKE/CLK on its east
   to x 37, A0-A3 on the west to x 46-47. A swap within banks 0/1 so each SDRAM side maps to its own half of the N face
   would fix it. It needs the coordinator's approval (LPF).
3. **The PHY's RX and the power stages' local nets:** RX_CTL/RXDx, and the SS, FB and ILM pins of U1301, U1303,
   U1313, U1311 and U1304. Route local nets under about 3 mm before fan() for those chips.
4. **The FT2232H's north pins:** +3V3_FTPHY, +1V8_FTDI and FT_OSCO are boxed into 4 mm. Move the SDRAM and the
   FT2232H about 1.5 mm south (the SDRAM to y -28) and put C1214/C1215 by Y1201.
5. **Rails:** +1V2, +2V5_AUXA, +1V2_HTX/HRX/VCCA and +3V3_ETH are walled in at their caps or pins. This is island and
   pour reach, for the router.

**The comparison runs at the hand-off** (seed 1, the routing helper's final code, nets in pieces after the first pass,
GND aside):

| Placement | First pass | Digital | Crossing | RF | launch_check --in2 failures |
|---|---:|---:|---:|---:|---|
| 18:21 | 199 | 105 | 32 | 61 | 38 |
| dig_t4 | 179 | 90 | 29 | 62 | 40 |
| **dig_t10 = build/placement.json (U107 in, no DLY_*)** | **158** | **78** | **30** | **54** | not run (stopped after its first pass) |

- On dig_t10, 75 escape ends got vias and 144 crowded pads got vias.
- Per-net lists:
  - build/route_first_pass_fails.txt (the campaign);
  - build/route_fails_1821.txt;
  - build/route_fails_dig_t4.txt;
  - build/route_fails_dig_t10.txt.
- The 36 or so --in2 failures on the newer runs are on the router's own 0.22 mm In2 legs (CLK_SM, Q0, Q2), laid next to
  vias and In3 copper already there. The planned lines are down to 1-2 (G0_D, G1_MQ).

### The campaign recipe (the routing helper's)

1. **Launch:** `tools/route_campaign.sh <tag> <repair_s> <pad_vias> <seeds...>`, e.g.
   `tools/route_campaign.sh c2 600 1 1 2 3 4 5 6 7 8`.
   - It copies build/placement.json to build/campaign/<tag>/placement.json and prints its md5.
   - Each seed runs `DRONECHIRP_PLACEMENT=<copy> DRONECHIRP_PAD_VIAS=<0|1> COSTASLINK_ROUTE_SEED=<k>
     DRONECHIRP_REPAIR_S=<s> DRONECHIRP_OUT=build/campaign/<tag>/s<k> python3 gen/board.py`.
   - Each seed writes its log.txt, board, project files and route_report.json into its own directory.
   - One core per seed; at most 12.
2. **Environment variables:**

   | Variable | What it does |
   |---|---|
   | `DRONECHIRP_PLACEMENT` | the placement copy to place and plan the escapes on |
   | `DRONECHIRP_OUT` | where the run writes everything |
   | `DRONECHIRP_PAD_VIAS` (1) | crowded-pad vias; 3-9 nets better |
   | `DRONECHIRP_BGA_FIRST` (1) | FPGA and eMMC nets first among the signals |
   | `DRONECHIRP_EXIT_FANS` (1) | fan the escape ends |
   | `DRONECHIRP_POWER_LOCAL` (25) | span limit, mm, for the power stages routed first |
   | `DRONECHIRP_REPAIR_S` | each repair pass's budget; 600 is plenty, repair barely helps |
   | `COSTASLINK_ROUTE_SEED` | perturbs the order |
   | `DRONECHIRP_SNAPSHOT=<file>` | saves the board after the first pass |
   | `DRONECHIRP_TRIAL=NET,...` with `python3 gen/board.py --planned` | routes only those nets on the planned copper and prints each one's pocket (about 7 min) |

   The pod's knobs also apply: `DRONECHIRP_LEAD`, `DRONECHIRP_EARLY`, `COSTASLINK_NEAR`.
3. **Run length:** about 4.5 min of planned copper, a 22-24 min first pass, the repair, then prune/widen/sweep and tidy.
   board.py then runs the refill: tune.report/match, silk.tidy_silk, fill, stitch_islands, tidy. About 55-70 min in
   all.
4. **Install:** `python3 tools/route_best.py build/campaign/<tag> --install`.
   - It ranks the seeds by nets left (GND aside), then by tracks.
   - It copies the best board to hardware/DroneChirp-ECP5.kicad_pcb, its route_report.json to build/, its log to
     build/route_<tag>_s<seed>.log, and the project files to hardware/.
5. **Checks:**
   - `python3 tools/pcb_check.py` (DRC; `--list KIND` re-runs it);
   - `python3 tools/launch_check.py --in2`;
   - `python3 tools/route_fails.py <placement copy> build/route_fails_<tag>.txt build/campaign/<tag>/s*`.

**The installed board** (hardware/DroneChirp-ECP5.kicad_pcb) is the 18:08 campaign's seed 1. It predates U107 and the
delay word's move, so it now fails schematic parity. The next campaign replaces it.

### What to try next (the routing helper's list, with the digital helper's in section 3)

**Router weaknesses:**
- Repair is almost useless at this failure count. One rip of +3V3 or another rail can run far past its budget.
- The router's own 0.22 mm In2 legs don't keep 1.2 mm from vias already there. Fix: route the IN2_FIRST nets right
  after revb_copper, before any fan-out, then apply `in2_routed`.
- Only 74-78 of about 165 escape ends get a via.
- The rail escapes' ends meet the ring capacitors (C1030, C1070 on B.Cu).
- In3 over the digital region is the +3V3 pour, so signals there have three layers. Try an In3 notch over the W face,
  so the eMMC, flash and microSD nets get four.
- A same-net hole-to-hole slipped through once (two HEAT3_I vias).

**Digital region:**
- Source-terminate at the FPGA end.
- Move FB1101 next to the PHY.
- Move the test-pad row at y 10.4 next to its rails; it pulls 18 rails across the board.
- Give the SDRAM's corner pins room now that their fan-out works.
- Give U1307 and the bead outputs room at y -5 to 2, where the rail escapes end.

**Crossing nets (30 on dig_t10):** the centre bridge is 20 mm and the two lane bridges 7 mm, with the In2 +3V3
cold-end pour across the strip above them.
- Open the In2 pour in front of the bridges.
- Route the crossing nets as a group before the RF block's signals.
- Move more control onto I2C, as the delay word went.
- Widening the centre bridge is the coordinator's last resort; it needs the thermal check rerun.

**RF block (54):** U501's inputs, G1_*, the ADC lines, the +2V5_CML/+2V5_SMP/+3V3_RF rails. Also the D301-A1 planned
track's clearance near (66, 137-144).

**Not yet run end to end:** the SDRAM fan-side fix and the inner-first exit fans (used only in t4/t10/p1821), and the
In2 keep-outs.

**Parity:** tools/route_campaign.sh, tools/route_best.py and tools/route_fails.py are new and need classifying in
tools/parity_manifest.json (the coordinator's), as does this file.


## 4. The delay word is an I2C write (2026-11-25)

- **U107** is a TCA6416A (C182336, WQFN-24) at (30.5, 121.5) on B.Cu beside U105. It sits at 0x20 on the FPGA-pMCU
  bus (PMCU_SDA/SCL; the pMCU is 0x31). VCCI is +3V3; VCCP is +3V3_DLY, the delay chip's own supply.
- **Ports:**
  - P00-P07 and P10, P11 drive D0-D9 straight;
  - P12-P14 drive LEN/SETMIN/SETMAX through 1 k, with 2.2 k down;
  - P15 drives FTUNE through a DNP 4.7 k;
  - P16, P17 are spare.
- **Power-up:** the ports are inputs, so every D pin and LEN/SETMIN/SETMAX read LOW. The delay is transparent at
  D = 0, the minimum.
- **Pin plan:** the 14 DLY_* balls left bank 6. POD and F9P_I2C are pinned by PREF in gen/fpga.py, so no other ball
  moved.
- **Gateware:** the coordinator gives the gateware agent the change. docs/INTERFACES.md section 2 has the port map and
  the register order: write the output registers before the configuration registers.

## 5. Thermal: final, accepted (don't undo)

- **The layout:** gen/heaters_ecp5.py, from sim/thermal_layout.py's search at 65 C with
  `--p-min 0 --p-max 2.45 --p-total 9 --hot-weight 0.75`. It was evaluated as placed:
  - build/thermal_layout_ecp5.json, in the pod's format with r_string 7.5, i_max 0.5, placement, anchors and note;
  - docs/images/ecp5/thermal_layout.png.
- **The acceptance (the coordinator):**
  - lab to prop wash within ±1.5 C: **1.43 C**;
  - the 40 C hot day to about 2.0 C, a known shortfall: **1.91 C**. Regulation holds from -1.6 to 40.0 C air;
  - the hottest critical part at or under 85 C: **84.8 C**, on the hot day;
  - set point 65 C (66 C was worse).
- **Hardware behind it:**
  - each heater string is five 1.5 ohm 2512s at up to 0.50 A (2.5 W a group);
  - set-point divider 6.04 k; emitter sense a 0.5 W 1206;
  - 9 W cap from the heaters' own 5 A buck; 7 W with the drone and USB both attached.
  - The firmware's constants and gains are the coordinator's. `make gen`, `make test` and `make check-gen` pass.
- **The monitor sampler U1403** stays at (49.8, 100.5) on B.Cu and stays powered. Under the clock section, it put the
  fan-outs over 85 C. Toggling it would move channel B's rows by up to 1.1 C.
- **If anything in the zone moves:**
  - freeze the placement (`THERMAL_PLACEMENT=build/placement_X.json`);
  - re-evaluate with `python3 sim/thermal_layout.py --show placed --tset 65 --groups 4 --p-max 2.45 --p-total 9`;
  - if it misses, re-search from build/tl_ecp5_rf_w65.json (`--start ... --restarts 0 --kicks 30 --hot-weight 0.75`).
  - The rules: no heater under the banks' and stub sections' via fields; the heaters off the centre bridge's exit.
- **The cover:** mech/cover.scad is redone for this outline. The SMA notches are at y 32 (left) and y 47.5 (right);
  it weighs about 54 g.

## 6. Open items, in order

1. **Route.**
   - Take the digital helper's placement and pass the placement gate.
   - Run the campaign (section 3's recipe) and install the best seed.
   - Then work the remaining failures by region:
     - the digital region: placement and the escape;
     - the crossing nets: the centre bridge, the lane bridges and layer budgets;
     - the RF block's rails and the op-amp's inputs.
   - Pin swaps within a bank are allowed: change gen/fpga.py, then gen/lpf.py and build.py, and tell the coordinator,
     because the LPF goes to the gateware.
   - Via-in-pad and 0201s are approved for BGA-adjacent fan-out.
2. **DRC to 0, silk included.** Use gen/silk.py and gen/tune.py, as on the pod; the tidy and refill steps are in the
   router recipe.
3. **tune.py:**
   - the SerDes DCU0 TX/RX pairs, matched within each pair;
   - the clock pairs, including CLK+/CLK- (about 1.2 mm apart);
   - the monitor clock (CLK_SM, on In2).
4. **Check In1 is solid under every RF line** (F.Cu CPWG over In1), and launch_check --in2 for the In2 lines.
5. **The as-laid row check and refit (PARITY X3/P14):**
   - run sim/as_laid_rows.py and sim/as_laid_fit.py (shared) on this board's copper;
   - refit rows A and B and any moved LC section;
   - check all four rows (D is D-7);
   - send the table to the coordinator before release.
6. **Release:**
   - `python3 mfg/make_release.py`. It has the parity gate and exports all six copper layers since today;
   - read FOOTPRINT_CHECK.txt, PLACEMENT_CHECKS.txt and PREVIEW_CHECK.txt (jlc_rotation, preview_check). The
     footprint check passes on a draft BOM today; the BWMMCX-KE's pad-count false alarm is fixed in the shared
     mfg/footprint_check.py;
   - `python3 mfg/cost_estimate.py` (it reads gen/board_info.py's 6-layer model);
   - launch_check in gerber mode.
   - Order notes: via-in-pad (POFV) under the BGA and the eMMC; consigned parts: the ECP5, the eMMC and the pod's
     lines (mfg/ consignments).
7. **Documents:**
   - docs/LAYOUT.md: Routing, the as-laid rows and Release (placeholders `<!-- ROUTING -->` and `<!-- ROWS -->`);
   - README status;
   - images of the routed copper;
   - docs/parity_status.json kept current.
8. **Questions for the coordinator:**
   - **Fit the ten MMCX test jacks or not?** Today they are on the BOM. The pod's rule (CLAUDE_PCB.md section 9) is
     "unpopulated in production". TRIG OUT (J1401) and the TX2 port (J1003/J1004) are separate questions.
   - **sim/power_paths.py**, the pod's LDO-rail study, is not ported. It is not a gate.

## 7. Don't undo

- **The heater layout** (gen/heaters_ecp5.py; R541 hand-placed past Q504's tab), the sensors, the 1.5 ohm strings and
  the 0.5 A scale.
- **U1403's spot**, and that it stays powered.
- **The four walled-in clock pins' fixes**, all in revb_plan.clocks():
  - C123 straight over U102.23 and C124 beside pin 22;
  - U103's VREF via;
  - CLK_FO2's legs laid in the band between U103 and U1401;
  - every S0 leg planned;
  - R120 under U104's pins 7-8.
- **The LMK1D1204's AC-coupling pairs:** side by side at the FPGA end (gen/place_digital.py, placed before bank 6's
  grid).
- **The trimmed under-BGA 0402:** pads 0.54 mm at ±0.47, 50 on via pairs, the decap margin at 0.04 mm.
- **Gates and library fixes:**
  - the EP pad map (LM76005, ADS7128, LM74800);
  - the eMMC's P6 ground ball;
  - REF_MON as LVDS in the LPF;
  - the delay word on I2C.
- **The thermal model's corrections** (sim/thermal.py):
  - band switches by their column;
  - the monitor sampler's heat;
  - the delay chip's heat apart from its LDO's.
- **The plot's extent fix** in sim/thermal_layout.py.

## 7. The coordinator's answers to the hand-off's open questions (2026-11-25, 20:05)

- **MMCX test jacks: fitted on the prototype boards** (bring-up needs them). The BOM keeps them; mark them as a
  production DNP group (the pod's CLAUDE_PCB.md section 9 rule). TRIG OUT and the DCU1 TX2 port are fitted in every
  build.
- **The SDRAM pin swap within banks 0/1: approved.** Keep every signal in its current bank and I/O standard, and keep
  CLK on a pin the gateware can drive with its ODDR. DQ bits can swap freely within the SDR part, and address and
  control lines are free within the bank.
  - Update the pin plan, the LPF and the docs.
  - Send the new ball list to the coordinator, who forwards it to the gateware (dc_platform.py must match the LPF).
- **The tools/route_* scripts** are forked in the parity manifest (this board's).
- **Widening the slot's centre bridge needs the coordinator's approval,** with the heater check rerun. So does any
  schematic, outline or stack change.


## 8. The routing agent's state (2026-11-25, 22:30; updated at the end of this section)

**Read with:** CLAUDE_CODE_CHAT.md "Routing agent" (every change, with the trial tables), and build/route_fails_t2_comb.txt
(the 93 nets that failed in all eight seeds of the best configuration so far, by region, with their pockets).

### 8.1 What changed

- **Placement** (gate passes; build/placement.json md5 4bb8b988..., 14 parts moved from the 19:32 file, which is
  build/placement_1932.json):
  - C512 at U507's V+ pin. It had been parked on channel A's planned ROW_AC_OUT line, a short.
  - R1437 0.15 mm east, clear of the planned D301-A1 line.
  - The LED row at 1.75 mm pitch, for its silk.
- **Library:** the RJ45's silk outline broken round its shield pads. In gen/silk.py, a footprint's own text is now an
  obstacle for the references.
- **tools/pcb_check.py (shared, pushed):** expected no-net pads via gen/board_info.NO_NET_OK (U1505's 120 JEDEC NC
  balls, an exact count).
- **The SDRAM ball swap** (approved): the same 39 balls in banks 0/1, in pin order. The list is in
  build/sdram_swap.json and went to the coordinator for the gateware.
- **Router knobs** (all in gen/routes.py unless noted; the defaults are unchanged, so a bare `gen/board.py` routes
  as before):

  | knob | what it does | best value so far |
  |---|---|---|
  | DRONECHIRP_FIRST_ONLY=1 | stop after the first pass (A/B trials, about 40 min with 13 running) | trials only |
  | DRONECHIRP_EXIT_LAYERS | which layers' BGA escape ends exit_fans gives a via | **F** |
  | DRONECHIRP_EXIT_V3=1 | exit_lanes: a via only for an end alone at its place, straight out | see 8.2 |
  | DRONECHIRP_EXIT_F_FREE=1 | the same through exit_fans' patterns | see 8.2 |
  | COSTASLINK_IN2_COST | In2's cost for the BOT/TOP layer sets (was 3.0) | **1.6** |
  | DRONECHIRP_PAD_VIAS_ALL=1 | crowded-pad vias over the whole board, not the digital region alone | **1** |
  | DRONECHIRP_SMALL_VIAS=sig,bb | the router's own vias for these nets at 0.3/0.15 mm (gen/router.py class "svia") | see 8.2 |
  | DRONECHIRP_PRIORITY=file | the nets named route first | no help: 93 of 139 failed again |
  | DRONECHIRP_DIG_IN3=none | no In3 +3V3 pour in the digital region | no help (-1) |
  | DRONECHIRP_CROSS_FIRST=1 | the crossing nets first among the signals | worse (+10) |
  | DRONECHIRP_IN2_EARLY=1 | the In2 50 ohm legs before the fan-outs (the hand-off's launch_check fix) | costs about 10 nets; still needed for --in2 |
  | DRONECHIRP_U107_ROT (gen/placement.py) | U107's rotation; at 270 its D0-D5 face north and D6-D9 east | see 8.2 |

- **tools/route_campaign.sh:**
  - each seed runs in its own session (s<k>/pid; stop one with `kill -- -$(cat s<k>/pid)`);
  - DRONECHIRP_SRC_PLACEMENT picks another placement;
  - DRONECHIRP_SNAP=1 saves s<k>/first.kicad_pcb after the first pass;
  - the caller's other DRONECHIRP_* reach every seed.

### 8.2 Results (first pass, nets in pieces, GND counted)

- **The hand-off's 19:32 placement:** 153-156.
- **EXIT_LAYERS=F + IN2_COST 1.6 + PAD_VIAS_ALL:** 120-131 over eight seeds (best: seed 4, 120: digital 53,
  crossing 28, RF 43).
- **The same with the router's signal vias at 0.3/0.15 mm (DRONECHIRP_SMALL_VIAS=sig,bb, c3): 104 and 111** (seeds 1,
  2), against 127 and 127 without. Seed 2: digital 47, crossing 26, RF 42. The c3b seeds are in 8.7.
- **The first pass decides it,** as the hand-off says. The order does not: the failures are walls laid before the
  router runs.

### 8.3 The walls, where they are (from first-pass snapshots, build/campaign/t2_comb/s4/first.kicad_pcb)

1. **The FPGA's faces.**
   - The escape plan brings each face's lines out every 0.4 mm. On every midline an F.Cu line runs over an In2 or
     In3 line (and B.Cu now and then): stacked at the same place along the face.
   - So a via straight out of any end of a stack blocks the lane on all four layers, and leaning vias block the
     neighbours' lanes.
   - With all layers fanned (the hand-off's exit_fans), the inner rows walled in the F.Cu ends. With F.Cu fanned
     alone, the inner ends are walled in 1 mm out (the W face's In2/In3 pockets all stop at x 30.4).
   - The real fix is in gen/bga.py: end each layer's escapes at their own depth, or offset the inner lines half a
     lane outside the body, so every end has a via spot clear of every other lane. Then exit_fans can give all of
     them a via. exit_lanes is the stopgap: it gives a via only to the ends alone at their place.
2. **The clock section's bottom side** (x 36-48, y 70-92).
   - The telemetry (U1407 ADS7128, U1405/U1406, U1414 and the Vtune follower) sits under U102 among its decoupling.
     U1407's pins have no via spot (ADC_FTUNE, SP7, VTUNE, SNS_SDA/SCL: pockets of 27-130 cells on B.Cu).
   - CLK_SM's 45 mm In2 pair runs down the same column (x about 48-50, y 62-100). Its 1.2 mm via ban and In3 keep-out
     make a 2.4 mm wall for vias across the column, so the column's east-west nets must cross on F.Cu or B.Cu.
   - Moving the telemetry (it has no thermal role) to the cold end or the zone's quieter edges is allowed now.
3. **The delay chip's corner** (x 27-46, y 112-130).
   - U105 and U107 (bottom) sit under R517, R423, R515 and R542 (top). Parts over a bottom QFN have no via spot.
   - Add the pMCU's fan-out and three heater strings at 0.6 mm crossing diagonally: DLY_D2-5, DET_A/B, HEAT2_I,
     Net-(U501A--) and Net-(Q502-B) fail there.
   - U107 at 270 degrees faces its port pins toward U105.
   - Move the four top resistors off U105's shadow. U105 itself is in the thermal model (0.55 W): move it only with a
     re-evaluation.
4. **Single pins with no via spot,** in every seed:
   - U1301 (LM74800): VIN_F, LM_CAP, Q1_G, OV_TOP. A power-stage track hugs its west pin row.
   - U1202 (FT2232H): +3V3_FTPHY, +1V8_FTDI. Its north pins are boxed in. The hand-off's fix: move the SDRAM and
     U1202 1.5 mm south, and put C1214/C1215 by Y1201.
   - U1311 HMUX_SS and +5V_HEAT_BUCK at x 76-78; U1307/U1308 (+1V2_VCCA, VCCA_PG); U1310 ISNS_5V_BUCK.
   - The RF block: U810's G1_CK, G1_INJP/N (C823, R813, R814); U202 FF_EN_A; C826 INJ1_N.
5. **Crossing nets** (about 26 in every configuration).
   - Most start at the FPGA's W-face ends (PMCU_*, PPS_*, REF_MON_*, ALERT_N, MON_SEL, TX_EN), so 1. above comes
     first.
   - The rest: RX2_P/N (111 mm from U1403, search budget), SNS_SCL/SDA, USB_CC1/2, TRIG_OUT, ISNS_* and the rails.
   - The centre bridge has room (20 mm, 4 layers). The approaches are the problem.

**Cores:** **at most 12** (the coordinator, 00:00 on the 26th). Three post-layout simulation agents and a pod fix
agent share the machine (docs/SIMULATION_PLAN.md). The 26 and 16 allowed earlier no longer apply. c3c (8 seeds) was
stopped for it. OMP_NUM_THREADS=1 for every
Python job that isn't a router seed.

### 8.4 The successor's jobs, in order, with acceptance numbers

The coordinator's order (placement and escape plan first, then routing). Before each campaign: the placement gate
(gen/board.py --planned, then tools/pcb_check.py --placement, exit 0). After each placement change: the thermal
evaluation, which must keep the accepted figures, prop wash <= 1.5 C, hot day about 2.0 C, hottest part <= 85 C:

    THERMAL_PLACEMENT=build/<placement>.json python3 sim/thermal_layout.py --show placed --tset 65 --groups 4 --p-max 2.45 --p-total 9

It takes about 3 min. Today's placement gives 1.43 / 1.91 C and 84.8 C, as accepted. Jason's Prompt 49 latitude
applies: the bottom side, growing the board (the cover in mech/ follows), widening the centre bridge, re-placing
regions. Schematic and stack changes still go to the coordinator.

1. **gen/bga.py: no end-of-stack via may block a lane.**
   - Give each layer's escapes their own exit depth. For example, F.Cu ends at 9.5 mm from the package centre, In2
     at 10.7, In3 at 11.9 (the escape-end zones run to 13.5).
   - Or plan the whole via field: each end a via, every passing line >= 0.385 mm from every via (0.15 mm track,
     0.15 mm space, 0.3 mm via), lines jogging between lanes.
   - Then give every end a via (exit_fans or exit_lanes).
   - **Target:** none of the FPGA-face nets in pieces after the first pass. Today about 25 of the digital 53 and about
     15 of the crossing 28 start at a face end: the walled-in ones in build/route_fails_t2_comb.txt with an "escape
     end" line.
2. **The clock section's telemetry out from under U102.**
   - Which parts: U1407 (ADS7128), U1405/U1406 (ADL5904s), U1414 (TMP1075) and the Vtune follower, with their
     passives, now on the bottom at x 36-48, y 70-92.
   - Where: the cold end, the zone's quieter edges, or a grown digital region. Keep each detector's input line short
     and the TMP1075 where it measures.
   - Consider CLK_SM's In2 leg (45 mm down the column, a 2.4 mm via ban). A shorter path, or a planned leg along a
     chosen corridor, would open the column.
   - **Target:** ADC_*, SNS_SDA/SCL, VT_BUF, DREF_T, DCLK_T, TP_CLK_R, PLL_MUXOUT, SQ_N and the U104/U102 local nets
     routed in the first pass (about 15 nets today).
3. **U105's shadow.**
   - Move R517, R423, R515 and R542 (top) off U105/U107's footprint area (bottom), so each pad has a via spot.
   - Give U107's port pins room toward U105. The 270-degree rotation alone did not help: 124/124 against 120/121.
   - U105 is in the thermal model (0.55 W): re-evaluate if it moves.
   - **Target:** DLY_D*, DET_A/B, HEAT2_I, HEAT4_I, Net-(U501A--) and Net-(Q502-B) routed in the first pass (about 10).
4. **The boxed single pins:**
   - U1301 (VIN_F, LM_CAP, Q1_G, OV_TOP): a power-stage track hugs its west pins. Route the chip's own nets in
     power_stages first, or keep 0.5 mm free in front of its pins.
   - U1202's north pins (+3V3_FTPHY, +1V8_FTDI, FT_OSCO): the hand-off's fix is to move the SDRAM and U1202 1.5 mm
     south and C1214/C1215 by Y1201.
   - U1311 (HMUX_SS, +5V_HEAT_BUCK) at the right edge; U1307/U1308 (+1V2_VCCA, VCCA_PG); U1310 (ISNS_5V_BUCK).
   - U810's G1_CK, G1_INJP/N (C823, R813, R814); U202 FF_EN_A; C826 INJ1_N.
   - **Target:** each routed in the first pass in every seed.
5. **Then routing:** a 12-seed campaign with the configuration below, aiming at 0 nets in pieces (GND aside). Then
   DRC 0, launch_check --in2 (see 8.6), tune.py, the as-laid rows, and the release gates (sections 2 and 6).

### 8.5 The router configuration: keep, and don't bother

**Keep** (the c2/c3 configuration):

    COSTASLINK_IN2_COST=1.6 DRONECHIRP_PAD_VIAS_ALL=1 DRONECHIRP_EXIT_LAYERS=F DRONECHIRP_SMALL_VIAS=sig,bb

The repair is still almost useless (0-2 nets); DRONECHIRP_REPAIR_S=600. Make these the defaults in gen/routes.py once a
campaign confirms them; until then they are environment settings, so `python3 gen/board.py` alone still routes as the
hand-off left it.

**Don't bother** (first pass against the configuration's 120-131, or the base's 153-156):
- DRONECHIRP_PRIORITY with the failed nets: 165.
- DRONECHIRP_DIG_IN3=none: 152, 153.
- DRONECHIRP_CROSS_FIRST: 164.
- Exit fans on inner ends only: 155, 159. No exit fans: 130, 135 (combined) or 141 (base).
- exit_lanes (DRONECHIRP_EXIT_V3): 121, 126, 126.
- U107 at 270 degrees: 124, 124.
- In2 cost 1.2: 124.

### 8.6 launch_check --in2 (a release gate)

- The router's own 0.22 mm In2 legs (CLK_SM, Q0, Q2) fail it when laid after the fan-outs; the hand-off counted
  about 36 failures a board.
- DRONECHIRP_IN2_EARLY=1 lays them before the fan-outs with their keep-outs. It costs about 10 nets in the first
  pass (132, 140).
- Better: plan those legs as fixed copper along a chosen corridor (revb_plan.clocks lays their escape vias already),
  with the In3 keep-out and via ban from the start. That also settles job 2's corridor.

### 8.6b From the pod's release run (the coordinator, 23:20)

- **tools/launch_check.py's gerber mode** had passed without measuring: it globbed *.gbr only, and with no BOARD_H it
  sampled off the board. The shared file is fixed and pushed. This board's gen/board_info.BOARD_H = 155.5 (=
  outline.L) is now set.
- **New in the shared release tools:** mfg/make_release.py --label, and two jlc_rotation entries.

### 8.6c A routing rule from the pod's simulation (the coordinator, 23:55; docs/SIMULATION_PLAN.md section 5)

**What the pod showed:** a 3.75 GHz clock pair's legs ran on different layers, P 38.6 mm on F.Cu (eps_eff about 3.4)
and N 42.7 mm on In2 (about 4.4). tune.py had matched their lengths, not their delays, so the skew was about 30-60 ps.

**The rule:**
- Both legs of every differential pair run on the same layer, all the way, with the same via count. That covers the
  5 GHz clocks (Q0/Q2, CLK/B CLK, CLK_FO2, CLK_SM), the DCU SerDes pairs (TX0/1, RX0/1, RX2, TX2), REFCLK/REFCLK1,
  P2C_CLK, REF_MON and the other LVDS/CML pairs.
- Match in delay, not length.
- Intra-pair skew at most 2 % of the period: 4 ps at 5 GHz.

**The pod's results** (the coordinator, 00:00):
- 11 of its 21 pairs failed the skew check.
- The worst were the GTP data and loopback lanes, 93-101 ps (0.38 UI). They had never been in tune.PAIRS.
- Pairs with one leg on In2/In3 and the other outer spread 10-25 ps from eps_eff alone, so tuning can't fix them.

**What the pod fix agent is pushing:**
- gen/tune.py matching delay (layer eps_eff plus vias) with every pair listed;
- a shared skew gate, sim/pair_skew.py.

Take both when they arrive (tune.py is forked: port it, and add this board's pairs: the DCU0/DCU1 data pairs,
REFCLK/REFCLK1, P2C_CLK, REF_MON, CLK_SM, CLK_FO2). Until then: every pair's legs on one layer class with equal via
counts, and the DCU data pairs in the matching.

**Not yet done here** (this agent's context ran out). The successor's work:
1. **Router.** Route a pair's second leg with layers= restricted to the layers its first leg used, and the same via
   count: route the P leg, read its layers from R.by_net, route N with route_net(..., layers=those) and allow_via only
   where P has a via. Or route the pair as one wide track and split it (CostasLink's coupled routing, if it is in
   the pod).
   - The planned pairs (pair_lines_by_plan, revb_plan.clocks, the SerDes escapes) are on one layer already. Check
     CLK_SM's and Q0/Q2's routed In2 legs, the REFCLK and P2C_CLK bb nets, and RX2_P/N (111 mm).
2. **gen/tune.py.**
   - leg_length's Dijkstra sums length only. Weight each edge by its layer's sqrt(eps_eff) (sim/rf_lines.py's lines:
     F.Cu/B.Cu CPWG or microstrip about 3.4, In2/In3 stripline about 4.4) plus a via's delay.
   - Report ps per leg, and meander to delay.
   - Add a check that fails when a pair's skew exceeds 2 % of its period (PAIRS gets each pair's frequency). Run it
     with the release gates.

### 8.6d Copper-drop rules from the pod's DC simulation (the coordinator, 00:10; SIMULATION_PLAN.md section 5, PARITY P25)

**What the pod showed:** five of six rails failed their drop limits. The ISNS_* nets (regulator to current shunt)
carry the whole rail current but were routed as 0.15 mm signals. The cold-end-to-zone feeds were 0.2-0.4 mm on
15 um inner copper. This board inherits the same netlist pattern.

**The rules:**
- ISNS_* in the power class: 0.6 mm or more, or a pour, with the shunt beside its regulator.
  - Here gen/routes.POWER_RE makes them "pwr5": routed at 0.3 mm, widened to 0.8/0.4/0.3 where there is room.
  - Raise the minimum to 0.6 mm, route them in power_stages, and keep each shunt beside its regulator in placement.
- The precision rails at under 1 % copper drop: +3V3_PLL, +3V3_RF, +2V5_CML/+2V5_SMP (this board's alias),
  +2V8_GNSS, +3V3_DLY, VCCA (+1V2_VCCA).
- Their feeds across the slot's bridges 1.0 mm or more, or pours, preferably on F/B. The bridges cut the inner fills
  for the thermal model, so check the outer layers' widths there.
- The 5 V entry and the heater feeds as pours, with 3 or more vias per layer change. No via above 1.0 A. IPC-2152,
  10 C rise.
- S3 (the simulation agent) runs the same DC check on the planned and the routed board.
- If the pod's remote sense on its precision TPS7A94s is adopted (a schematic change), the coordinator brings it here.

### 8.6e S3's DC drop check on c3 seed 1, and the PDN placement rule (the coordinator, 00:20)

S3's plots are docs/images/ecp5/sim/pi_dc_ecp5_*.png (preliminary). Copper drop at 70 C:
- +3V3_PLL 5.5 %: 69 mm of 0.2 mm on In2 is 108 mV alone.
- +3V3_RF 4.1 %; +2V5_CML 3.2 %. The precision limit is 1 %.
- +5V_HEAT 8.3 %: 2.0 A over 0.3 mm of ISNS_HEAT on F (a 37 C rise), 0.6 mm on In3 (38 C), and single vias at 2.0 A.
- +1V2 passes, but widen its In3 island's neck (1.0 A).

**Widths:** every regulator output, ISNS_* net and rail feed is in the power class.

| current | width |
|---|---|
| 0.3 A or less | 0.6 mm or more |
| up to 1 A | 1.0 mm |
| 2 A | 1.5 mm or a pour |

Use the outer layers (35 um) or pours for long runs. Put 2 or more vias per layer change at 1 A or more, 3 or more at
2 A.

**Do these as planned copper or pours before the next campaign:** they reshape the board's congestion. The big ones
are +5V_HEAT and the precision feeds across the bridges.

**PDN placement (P26):**
- Each NB7V52M, ADCLK944 and LMX2572 supply pin gets its 100 pF and 100 nF within 1 mm: on the same side, or beneath
  on a shared via.
- Add a 1 uF per flip-flop pair. This schematic addition is approved.
- The RF block is the pod's copy, with the same 4-10 mm distances. Move those capacitors here too, the second
  fan-out U1401 and the monitor sampler U1403 included.
- Rerun the thermal evaluation if the zone changes materially.

**Order for the successor:** 8.6d/8.6e (power copper and decoupling) together with 8.4's placement jobs 2-4, since
both reshape the same areas. Then 8.4 job 1 (the escape plan), the gate, and a campaign.

**Parity at the stop:** FAIL. The pod holds newer shared files the coordinator has not yet pushed here: sim/pi/*,
sim/em_lib/*, sim/pair_skew.py, sim/rf_lines.py, sim/em_region.py, sim/gnss_chain.py. Nothing of this board's differs.

### 8.7 Where it stopped (2026-11-26, 00:20)

**Installed:** hardware/DroneChirp-ECP5.kicad_pcb is **c3 seed 1**. It uses the configuration in 8.5 with 0.3 mm
signal vias.

| | |
|---|---|
| nets in pieces, GND aside | **101** (first pass 104; the repair took back 2-3) |
| tracks, vias | 12,030 and 3,234 |
| files | build/route_report.json, build/route_c3_s1.log, the first-pass snapshot build/campaign/c3/s1/first.kicad_pcb |
| DRC | 172 items: 171 unconnected, 1 dangling track. No clearance, silk, edge, hole or parity item |
| launch_check --in2 | 23 failures, all on the router's own 0.22 mm In2 legs (8.6) |

**The previous install** was c2 seed 4: 119 nets in pieces, DRC 197 (196 unconnected, 1 dangling), --in2 26.

**Still running at the stop** (their logs and first.kicad_pcb are in their own directories):
- c3 seed 2 (first pass 111);
- c3b seeds 3-8, the same configuration. First passes: s4 113, s6 108, s7 111, s8 113.
- t5_pwr seeds 1-2 (finished at 00:30): 0.3 mm vias for the "pwr" rails too gave **103 and 110**, against c3's 104
  and 111. That is no real gain, and 8.6d asks for more and larger vias on rails, so leave the rails at 0.45 mm.
- c3b's first passes, all six: s3 118, s4 113, s5 106, s6 108, s7 111, s8 113.

**To finish the job:**
- `python3 tools/route_best.py build/campaign/c3b` ranks c3b's seeds. Install from whichever of c3 and c3b holds
  the lowest count.
- Stopped and not to be rerun: c3c (8 seeds) and c3b seeds 9-12 (the core budget).

**Not started:** tune.py on the routed pairs (8.6c), the as-laid rows (needs the final copper; the rows' own copper
is planned and the same in every seed), and the release.

**The FIRST PASS lines** of c3's two seeds, by region: build/route_fails_c3.txt (digital 49, crossing 29, RF 46 over
the union of the two). The 93 always-failing nets of the c2 configuration are in build/route_fails_t2_comb.txt.



## 9. The layout rework agent (2026-11-26, from 00:15; in progress, updated as results land)

**Read with:** CLAUDE_CODE_CHAT.md "Layout rework agent" (every change, in order).

### 9.1 Changes in code (all behind environment knobs until trials settle them; defaults noted)

| knob (default) | file | what |
|---|---|---|
| DRONECHIRP_ESC_DEST (0) | gen/bga.py | destination-aware escape layers: a midline's F.Cu slot to a net staying on top within 30 mm; bottom-bound nets to B.Cu/In2 (via in pad); cross-slot nets to In2; emptier midline first. Placement with it: build/pl_escdest.json |
| DRONECHIRP_EXIT_VIAS (""; need/all) | gen/routes.py exit_vias | the FPGA's end vias only in lanes no other end shares (ball rows 0.6 mm out, midlines 0.9 mm), in place of exit_fans; the eMMC keeps exit_fans |
| DRONECHIRP_TRIAL=@bga | gen/routes.py trial | a planned build that routes the bb nets, then every escape net in autoroute's order; prints the count in pieces |
| DRONECHIRP_STOP_AFTER_BGA (0) | gen/routes.py autoroute | a full build that exits right after the last BGA net in the signal order (the full pass's real order up to them) |
| DRONECHIRP_BGA_BEFORE_NEAR (0) | gen/routes.py autoroute | the escape nets before join_near's ~200 short hops |
| DRONECHIRP_POWER_LOCAL_SIG (1) | gen/routes.py power_stages | the power chips' own short nets before their wide power tracks (U1301, U1304, U1311 pins boxed in every c2/c3 seed) |
| DRONECHIRP_POWER_CLASS (0) | gen/routes.py power_hops/power_stitch | P25: each rail's current path pad to pad at 1.5/1.0/0.6 mm by current (from sim/pi/cases_ecp5.py), outer layers first, necked at fine pins and widened after; companion vias (2 at 1 A, 3 at 2 A); the router's rail pass and widening aim at the class widths |
| DRONECHIRP_RETURN_VIAS (1) | gen/routes.py return_vias | after routing, a ground via within 1.0 mm of every rf/bb via (S3 §5 (f)) |
| DRONECHIRP_TP_NEAR (1) | gen/place_digital.py tp_near | the digital test pads beside their rails' copper (the y 10.4 row pulled 18 rails 13-66 mm) |
| DRONECHIRP_HW_FROZEN (unset) | gen/board.py, gen/placement.py | netlist and footprint library from a frozen copy (build/frozen_hw), so a schematic build can't break a trial |
| (always) | gen/place_digital.py | C1214/C1215 under Y1201; C1086/C1087 (2 x 22 uF, +1V2) at the island's arm east of the package |
| (always) | gen/routes.py dig_pours | the In3 +3V3 pour's notch 13.5 mm west of the FPGA (was 12.5) |

tools/trial_run.sh <name> <placement> [VAR=value...] runs one build in its own session (build/trials/<name>/pid) with
the kept settings and the frozen hardware; TRIAL_FULL=1 makes it a full build.

### 9.2 Findings so far

**Phase A (the escape plan): the lane-aware escape does not help; the W face's southbound traffic is the wall.**

TRIAL=@bga (each a planned build, then the bb nets and all 144 escape nets in autoroute's order, nothing else; about
75 min each under the machine's load of 50-60), first-pass escape nets in pieces:

| variant | placement | in pieces |
|---|---|---:|
| a_base: c3's escape, exit_fans on F.Cu ends | build/placement.json | 34 |
| e_old_need: c3's escape, exit_vias need | build/placement.json | 29 |
| c_dest_need: ESC_DEST + exit_vias need | build/pl_escdest.json | 35 |
| (b ESC_DEST + F fans; d ESC_DEST + exit_vias all: stopped at 12 and 14 when the others had 7-16) | | |

- The isolated trial reproduces the full pass (c3: 33-34), so the walls come with the escape and the planned copper,
  not join_near's hops.
- **About 20 of the ~30 are the same nets in every variant:** the W face's nets bound **south** (PMCU_SCL/SDA/NRST,
  ALERT_N, TX_EN, RX_SEL, GNSS_EN, MON_SEL, PPS_F9P, PPS_GPSDO, REF_MON_P/N, PROGRAMN, JTAG_TMS/TDO/TCK, INITN,
  F9PB_READY, SPARE7_x). Their pockets sit at or within a few mm of the W face's ends (c3's PPS_F9P: In2 to x 31.6;
  PMCU_NRST In2 to 31.6). The W face carries 62 lines in 15 mm; about 15 of them must turn south (to the pMCU and the
  zone through the centre bridge) across the westbound ones, then through four rows of bottom-side resistors with a
  via on every pad (x 17-31, y -3 to 5: JTAG/config/flash pull-ups, REF_MON's termination, the F9P links' parts).
- **What I changed for it so far (placement, in pl_b6 and later):** bank 6's pull-ups and series parts on those nets
  (R401-R404, R435, R907) from x 10-15 (each net went west and came back) to a column underneath at x 31.2, y -0.9 to
  5.6, on the way south (DRONECHIRP_B6_SOUTH=1).
- **The structural fix I recommend (not done):** escape the ~12 cross-slot balls of bank 6 (G1, H2, H4, J3, J4, K1-K4,
  L3, L4, P1 and GNSS_EN's) **south through the ball field** on inner-layer vertical midlines (columns 1-6 on In3 and
  B.Cu; In3's +1V2 island and the core's caps are east of column 6), out of the S face's west part (x 33.8-37.8,
  y -5.0), whose inner layers are empty (the SerDes leave on F.Cu only), then down the SerDes corridor's inner layers to
  the centre bridge. The W face then carries only westbound lines. It needs: those rows' other W-face inner escapes on
  F/In2 only (gen/bga.py: plan the south runs first, so Escape.ok keeps the rest off them); the south ring capacitors
  on B.Cu at x 33-38 moved; the series parts above on the corridor's edge. **Or** a bank-6 pin swap putting the
  cross-slot nets on the balls nearest the SW corner (rows T-V; asks the coordinator, LPF change).

### 9.2b The next lever if ESC_SOUTH doesn't clear the southbound nets (the coordinator, 01:55, approved in advance)

**Re-plan those signals' FPGA balls by direction.** Put the nets bound for the zone on balls that face it: the S face
and the SW corner's banks.
- The nets: the pMCU bus (PMCU_SCL/SDA/NRST, ALERT_N), TX_EN, RX_SEL, GNSS_EN, MON_SEL, the PPS lines, REF_MON_P/N,
  and JTAG/config where the hardware allows it.
- Approved in advance as long as each signal keeps a legal bank and I/O standard: REF_MON stays an LVDS-capable pair;
  PPS stays on a clock-capable pin if it is one now.
- The steps:
  1. edit gen/fpga.py;
  2. regenerate gen/lpf.py's output and run build.py (ERC, pin audit, net_check);
  3. send the coordinator the new ball list for the gateware (dc_platform.py must match the LPF).
- The coordinator's note: it is often cheaper than escape gymnastics. gen/bga.pinswap_gain already measures W-face swaps
  (35 signals, 104 crossing pairs to 0).

### 9.2c Leftovers for the successor

- **Return vias:** four planned clock vias have no ground via within 1.0 mm: Net-(U103-Q2), CLK_FO2_N, CLK_S0_P and
  CLK_SM_P. Nudge the neighbouring parts, or move the clock via, so a GND via fits.
- **P26:** U1403.12's 100 pF/100 nF stand 3.0-3.9 mm from the pin, blocked by its Q block C1423 and FL3403.
- **U105's shadow:** R515 is still in it (no spot within 5 mm with room for its vias).
- **U810's boxed pins:** G1_CK and G1_INJP/N (C823, R813, R814) are unchanged (the fork's trial: walled in at C823.2
  on top).
- **CLK_SM's In2 corridor:** not planned. It could go in revb_plan.clocks; check it against U1405's new spot near the
  leg's start.
- **gen/bga.py's ESC_DEST and routes.exit_vias:** they gave nothing (9.2). They are left in, off; remove them if they
  stay unused.

### 9.3 The RF-block fork

A fork of this agent owns the RF block (y > 13) and the schematic: P26's capacitors (C1463-C1476 so far) and the
2 x 22 uF (C1086/C1087), the telemetry out from under U102, U105/U107's shadow, U810's G1 parts, the RF test pads,
the cold-end shunts beside their LDOs, return vias in revb_plan, and the thermal re-evaluation. Its placement output is
build/rf_<tag>.json; build/placement.json is regenerated by me from both sets of code.

### 9.4 Where it stopped (2026-11-26, about 01:50; context long, handed back)

**Still running when handed back** (all with DRONECHIRP_HW_FROZEN=build/frozen_hw, which matches hardware/'s 00:36
netlist; stop any with `kill -- -$(cat <dir>/pid)`):

| run | what | read |
|---|---|---|
| build/trials/s_south | TRIAL=@bga on build/pl_south.json with DRONECHIRP_ESC_SOUTH=1 (the south escape) | its "TRIAL @bga:" line; compare a_base's 34 |
| build/campaign/r1/s1, s2 | first pass only (FIRST_ONLY, SNAP) on build/pl_b6.json: all digital placement changes, the fork's RF work as of 01:20, power class off | "in pieces before the repair"; compare c3's 104/111; `tools/route_fails.py` |
| build/campaign/r1p/s1, s2 | the same with DRONECHIRP_POWER_CLASS=1 | the same; the power class's cost in nets |
| build/trials/gate_m0, gate_m1 | planned builds of the merged placements build/pl_merge_s0.json / pl_merge_s1.json (ESC_SOUTH 0/1, POWER_CLASS=1) | then `python3 tools/pcb_check.py --placement --board build/trials/gate_m<k>/DroneChirp-ECP5.kicad_pcb` |

The fork's two detached trials (build/trial_rf_base, build/trial_rf_c) end on their own timeouts by about 02:13.

**The gate on an earlier planned build (gate_tp: pl_tp, the fork's RF work mid-way)** failed with 218 clearance and
20 hole_clearance items. Neither was a placement fault:
- The clearance items were the GNSS nets against the GND fill: they had just joined the RF class (0.25 mm gap) and the
  board was filled under the old rule.
- The hole-clearance items were the SMA launch-antipad rule hitting the MMCX pick-off jacks J702/J802, once G?_TP was in
  the RF class. TP/TPR are now out of GNSS_RF_RE.

Confirm on gate_m0/gate_m1.

**The successor's order:**
1. Read s_south.
   - If ESC_SOUTH clears most of the ~20 southbound nets, make it the default: gen/bga.py ESC_SOUTH "1", and
     build/placement.json from `DRONECHIRP_ESC_SOUTH=1 python3 gen/placement.py` (pl_merge_s1 is that).
   - If it doesn't, take 9.2b, the pin re-plan.
2. Read r1/r1p. Keep the power class (P25 needs it) unless it costs many nets; then hand S3 the planned board for
   sim/pi/dc.py (ask the coordinator).
3. Pass the gate on the merged placement, then run a 12-seed campaign with these settings:

       COSTASLINK_IN2_COST=1.6 DRONECHIRP_PAD_VIAS_ALL=1 DRONECHIRP_EXIT_LAYERS=F DRONECHIRP_SMALL_VIAS=sig,bb
       DRONECHIRP_POWER_CLASS=1 DRONECHIRP_ESC_SOUTH=<per 1> DRONECHIRP_HW_FROZEN=build/frozen_hw (or the live hardware/)

   Use tools/route_campaign.sh with DRONECHIRP_SRC_PLACEMENT, then route_best.py --install.
4. Then the 9.2c leftovers, tune.py/pair_skew.py (8.6c; this board's pairs aren't listed yet; EEFF_OUTER is now about
   3.15), DRC 0, launch_check --in2, the as-laid rows.

**s_south's result (after the hand-back, about 02:15):**
- ESC_SOUTH left 28 escape nets in pieces, against a_base's 34.
- In pieces: EMMC_D5_J, EMMC_D4_J, SDRAM_A5, EMMC_CMD, EMMC_D0, SDRAM_A12, SDRAM_DQ5, TELEM_RX, SDRAM_DQ1, UART_RX,
  TELEM_CTS, F9PA_READY, ETH_INT_N, LED0, PROGRAMN, JTAG_TDI/TMS/TCK, REF_MON_P/N, ALERT_N, PMCU_SCL/NRST/SDA, PPS_F9P,
  TX_EN, PPS_GPSDO, TRIG_OUT.
- The southbound nets still fail, now beyond the S face's exits (look at build/trials/s_south/trial.kicad_pcb south of
  the FPGA).
- **So take 9.2b (the pin re-plan by direction) next.** ESC_SOUTH can be kept as the escape for whatever ends up on the
  west half.

## 10. Layout agent 3 (2026-11-26, from 01:50; updated as results land)

**Read with:** CLAUDE_CODE_CHAT.md "Layout agent 3" (every change, in order).

### 10.1 What changed

- **The pin re-plan by direction (9.2b, done).** gen/fpga.py moves the 11 zone-bound lines from bank 6 (W face rows
  G-L) to bank 3's south-east corner, which faces the centre bridge: ALERT_N U18, GNSS_EN R20, MON_SEL P20, PMCU_NRST
  P19, PMCU_SCL U19, PMCU_SDA T19, PPS_GPSDO L18 (GR_PCLK3_1), REF_MON_P/N L20/M20 (PCLKT3_1/PCLKC3_1), RX_SEL T20,
  TX_EN U20. Old balls: build/fpga_pins_before_replan.json. ERC 0, pin audit PASS, net_check 204/204, doc_check 0.
  The LPF is regenerated; the gateware's pinmap.py / pins_provisional.json / dc_platform.py are the gateware agent's
  (the ball list went to the coordinator at 02:20). Frozen netlist for trials: build/frozen_hw_rp.
- **gen/place_digital.py:** se_corner() (after fpga_decaps) places REF_MON's termination in one row at y -8.4,
  x 51.8-55.8, underneath, and the pMCU/ALERT_N/TX_EN/RX_SEL pulls in a column at x 51-52, y -3.5 to 3.3; their old
  SW slots are left empty. R1436 (TRIG_OUT's pull-down), which overlapped R1503-R1508 in every merged placement, is
  underneath at (34.1, -24.7).
- **gen/place_rf.py / gen/revb_plan.py:** return-via spacing 0.65 mm; P26's top-side fallback for a bottom chip
  (_p26_top(side), p26_copper reads the caps' side from the placement JSON); R515 beside Q502's base. The RF corner
  helper owns these files from 02:40 (10.3).
- **Placements:** build/pl_rp.json (the re-plan), pl_rp2/pl_rp3 (+ the place_rf changes). Commands:
  `env OMP_NUM_THREADS=1 DRONECHIRP_HW_FROZEN=$PWD/build/frozen_hw_rp PLACE_OUT=pl_X python3 gen/placement.py`.
- **Correction:** P26 misses 4 of 15 pins (U103.8, U103.13, U1401.8, U1403.12) in the RF fork's own rf_c.json and in
  every merged placement, not 1 of 15.
- **Coordinates:** a .kicad_pcb's coordinates are the placement's plus (25, 105).

### 10.2 Results

| run | what | result |
|---|---|---|
| s_south | TRIAL=@bga, ESC_SOUTH=1, old pins, no power class | 28 escape nets in pieces (a_base 34); the southbound ones still fail |
| r1 s1/s2 | first pass, pl_b6 (phase B), old pins, power class off | **120 / 121** (c3: 104/111). Union by region: digital 60, crossing 27, RF 59 (c3 49/29/46); 17 rails among them. build/la3/fails_r1.txt |
| r1p s1/s2 | the same, power class on (the hand-back's power code) | **140 / 143** (437 nets): the power class as it was costs about 20 nets; its hops ran along the RF chips' pin rows (LOOP0_P, LOOP1_P, G0_MUX_N walled by them). The power helper's rework addresses both |
| gate_m0 | planned board, pl_merge_s0, power class | 17 items: R1436's 12 (fixed) + 5 power-class clearance at the LDOs (fixed by neck_clear) |
| gate_rp | planned board, pl_rp (the re-plan), power class | 6 items, all power-class clearance at U106/U404/U405 (neck_clear's; gate_rp predates it). Nothing from the re-plan |
| rp_bga | TRIAL=@bga on pl_rp, power class | **30** escape nets in pieces. TX_EN, RX_SEL, GNSS_EN, MON_SEL, PMCU_NRST now route from bank 3; REF_MON, ALERT_N, PMCU_SCL/SDA, PPS_GPSDO fail mostly on the search budget (120-140 mm), PMCU_SCL also walled at U407.45. The rest: the W face's eMMC/SD/TELEM/UART, JTAG/config, LED0-3, SDRAM_A0/A2/A12/DQ1/DQ2/DQ5 |
| diag_rp | 24 always-failing RF/bb nets routed alone on planned copper | walled by planned copper: G1_DB, G0_DB, REF_SQIN, G1_CK, G1_INJP/N (RF corner helper); LOOP0_P, LOOP1_P, G0_MUX_N (walled by power-class hops, the RF helper found); USB_DM (J1201.A7: local_first laid USB_DM_F across the pin row); VIN_OV/VIN_F (U1301: boxed by its neighbours' local lines). RX2_P/N: search budget. CLK_SM, Q2, Q0_N route whole alone |
| diag2 | USB_DM/DP, VIN_OV/F, MUX_ILM, HMUX_SS, USB_D*_F alone on pl_rp3 with the new routes.py | USB_DM, USB_DP, VIN_OV whole (and VIN_EN, TRIG_Y2 by the swap). Still walled, F.Cu-only pockets at a pin: VIN_F (U1301.2/3, R1303.1), MUX_ILM (U1304.10), HMUX_SS (U1311.11), USB_DM_F (U1202.7, a channel along x 44.7, y -69.5..-66.1) |

**Code since (gen/routes.py):** neck_clear() (wide tracks narrowed only where an exact KiCad shape test collides; 5 of
5 on gate_m0, 0.3 s); local_first() skips the USB/MDI pairs and retries a boxed net by ripping its nearest earlier
local line (_local_swap); usb_c_jumper() (J1201's A7-B7 on F.Cu inside the row); the bb and signal passes' search
budgets scale with span past 40 mm.

### 10.3 Helpers

- **Pair-skew helper** (from 01:55): the pod's tune.py into gen/, this board's PAIRS_BY_BOARD and THROUGH entries in
  the shared sim/pair_skew.py, launch_check --return-vias, and the pod's pair router (ROUTE_PAIRS / pair_hug /
  router.HUG) behind DRONECHIRP_ROUTE_PAIRS (default 0). Its trial: build/trials/pairs_t1.
- **RF corner helper** (from 02:40): the four P26 pins, the four return vias (Q2, CLK_FO2_N, CLK_S0_P, CLK_SM_P),
  U810's G1_CK/G1_INJP/N, the RF nets diag_rp finds walled in by planned copper. Placements build/pl_rf<k>.json,
  gates build/trials/gate_rf<k>.

### 10.4 Notes for the successor (the coordinator, 2026-11-26 03:45)

- **Postage stamps:** when a net fails, save a picture of the router's own obstacle grid around that connection at
  the moment it fails (the cells, per layer, with whose copper walls it). By the end of a run later nets cover what
  walled it in; on an earlier ECP5 board that found causes a day of blind rebuilds missed (~/OpticsPCBs/CLAUDE_PCB.md,
  the router lessons near line 1150). The POCKET lines give only the walled-in region's box, not the walls.
- **Don't use Freerouting:** it was tried on an earlier board and made things worse.
- **The long zone-bound runs** (REF_MON, ALERT_N, the pMCU bus, PPS_GPSDO, 120-140 mm from bank 3 to the pMCU U407 at
  (37-43, 108-115) and the zone): besides the search budget (now scaled with span), an option to weigh is the pMCU, or
  a small buffer, nearer the centre bridge. Recorded as an option only; not done.
- **Walls still open from diag2** (each an F.Cu-only pocket at a pin, no via spot): VIN_F (U1301.2/3, R1303.1; a
  power path, the power helper's), MUX_ILM (U1304.10), HMUX_SS (U1311.11), USB_DM_F (U1202.7). And PMCU_SCL at the
  pMCU's own pin U407.45 (rp_bga).

### 10.5 The order from here (approved)

0. (05:05) Helpers still running at the hand-back: the power helper (S3b's six fixes; frozen_hw_rp2; its gates
   build/trials/gate_pw<k>) and the output helper (the output-match set; frozen_hw_rp3, which supersedes rp2; its
   gates build/trials/gate_out<k>). Their bullets in CLAUDE_CODE_CHAT.md say where they got to. The final placement
   uses build/frozen_hw_rp3 once it exists.
1. Integrate the RF corner helper's latest placement code (build/pl_rf<k>.json, its log lines in CLAUDE_CODE_CHAT.md)
   and the power helper's code and netlist (build/frozen_hw_rp2) into one placement:
   `env OMP_NUM_THREADS=1 DRONECHIRP_HW_FROZEN=$PWD/build/frozen_hw_rp2 PLACE_OUT=pl_final python3 gen/placement.py`.
2. The gate: `tools/trial_run.sh gate_final build/pl_final.json DRONECHIRP_HW_FROZEN=$PWD/build/frozen_hw_rp2
   DRONECHIRP_POWER_CLASS=1 DRONECHIRP_TRIAL=NONE`, then (after the build has fully ended)
   `python3 tools/pcb_check.py --placement --board build/trials/gate_final/DroneChirp-ECP5.kicad_pcb`: 0 items besides
   unconnected/dangling.
3. Send the coordinator the planned board's path for S3b's DC re-check, before any long campaign.
4. A 10-seed first-pass campaign (FIRST_ONLY, SNAP), then a full one:
   `DRONECHIRP_SRC_PLACEMENT=build/pl_final.json OMP_NUM_THREADS=1 DRONECHIRP_HW_FROZEN=$PWD/build/frozen_hw_rp2
   COSTASLINK_IN2_COST=1.6 DRONECHIRP_PAD_VIAS_ALL=1 DRONECHIRP_EXIT_LAYERS=F DRONECHIRP_SMALL_VIAS=sig,bb
   DRONECHIRP_POWER_CLASS=1 [DRONECHIRP_ROUTE_PAIRS=1 once the pair-skew helper's test passes] [DRONECHIRP_FIRST_ONLY=1
   DRONECHIRP_SNAP=1] tools/route_campaign.sh <tag> 600 1 1 2 3 ...`
   (route_campaign.sh passes neither OMP_NUM_THREADS nor the frozen netlist itself: set both). ESC_SOUTH stays 0
   (nothing southbound is left on the west half but PPS_F9P and F9P B's links, which go south-west).
5. Rank with tools/route_best.py, install the best, then DRC, launch_check --in2 and --return-vias, tune.py and
   sim/pair_skew.py, and S2b/S3b's as-laid checks before the release rows.

### 10.6 The pair-skew helper's result (done, 03:55)

- **sim/pair_skew.py** (shared, pushed twice after --diff): this board's 29 pairs (5 GHz clocks 4 ps, 312.5 MHz
  64 ps, 200 MHz 100 ps, 5 Gb/s data 4 ps), each leg to its receiver, and 4 THROUGH sums (loopback/sampler + RX0/RX1
  through U711/U811). The gate fails the old routed board (24 of 33 rows) and passes nothing it can't follow.
- **gen/tune.py** is the pod's (delay matching, eps_eff and vias; PREFER keeps the old per-pair meander layer); the
  old one is build/tune_old.py. On the old route it brings most pairs to 0.0 ps; TX2 still fails its eps_eff corners
  (P on F, N with 11 mm on In2: the layer-class rule); no meander room on CLK_FO2, loopback 1, the sampler outputs and
  injection 0.
- **The pair router** (gen/router.py HUG, routing.route_net(hug=), routes.py "(the pair-skew helper) Differential
  pairs routed as pairs": ROUTE_PAIRS (47 entries), pair_hug, route_pairs) is behind DRONECHIRP_ROUTE_PAIRS (default 0).
  Its test (build/trials/pairs_t1, @bga on pl_merge_s1): runs clean, but the second leg does not hug the first (the
  A* heuristic assumes unit step cost, so a 0.3 hug step is out-guessed; via steps get no discount), and 38 escape nets
  were in pieces with no same-placement baseline. **Leave it off** until the hug is fixed (scale the heuristic by HUG
  or confine the second leg to a ~1 mm corridor round the first, vias only near the first's) and A/B'd on one
  placement.
- **Closed by me after its report:** BB_PINS gets U104's OUT3 (15/16: REFCLK1's 70 mm hop had been a 0.15 mm slow
  signal); return_vias also covers the 38 pair legs of "sig" kind (FAST_SIG_RE).
- **Left (revb_plan's, the RF helper's file):** the planned sampler-to-mux lines are asymmetric (G*_MQ F+In2 with two
  vias, G*_MQB F only, +28.6 ps) and CLK_FO2 is +16 ps (P 6.75 mm, N 3.99 mm).

### 10.6b Router fixes ported from the pod (05:15, PARITY X4)

- gen/router.py: a via's continuation tested against the line's width class on its new layer.
- gen/routes.py: the slots and cut-aways as "<edge>" obstacles of every width class (clear 0.3).
- Both are untested in a build here: the first build after 05:15 must show them harmless (no new failures) and the
  power class's slot/edge items gone.

### 10.7 The RF corner helper's result (done, 04:58)

- **P26 15 of 15 pins** (U103.8/.13 and U1401.8 at 0.50 mm on corner vias past the row end; U1403.12's 100 pF/100 nF on
  the top over a shared via at (50.80, 99.04), 1.03 mm). Q2's start re-planned (vias at (42.38, 64.35)/(42.83, 64.84),
  In2 pair north at x 42.38/42.88; R113/R114 on stubs beside them); p26_copper lays copper only at pins the placement
  satisfied (JSON key "p26"): rev B's clock legs 0 refused (was 9).
- **Return vias: none missing** (Q2_GND, SM_GND (CLK_SM's vias moved 0.2-0.3 mm), FO2_N and S0_P on U1401's corner
  GND pins: filled/capped via, as the FPGA's escapes; the samplers' D vias get theirs, which also freed G0_DB/G1_DB).
- **Now whole alone on the planned copper:** G0_DB, G1_DB, G1_CK/CKB (new revb_plan.g1_clock_legs), REF_SQIN (new
  ref_sqin_via), CLK_FO2, CLK_S0, G0_CK, CLK_SM, Q2, Q0_N, CLK_S1_N.
- **Still walled (for the successor):** G1_INJP/N at R813.1/R814.1 (R819, R813/R814 and the D lines box F.Cu; G1_D's
  In2 line closes In3 and B beside it: move R819/R810 or R813/R814); G0_INJP/N at C727.1/C728.1 (not looked at);
  CLK_S1_P (its pull-down R1407 under G1_D's In2 line, in its keep-out); LOOP0_P, LOOP1_P, G0_MUX_N (power-class hops,
  the power helper's); Q2_N at its far end C304.1 (flip-flop B, as before).
- **Gate on pl_rf3 (gate_rf3):** 14 items, none in RF planned copper: 7 clearance and 7 copper-edge items, all
  power-class tracks (passed to the power helper). launch_check --in2: 7 failures, as in diag_rp.
- **Thermal unchanged** (pl_rf2: 1.43 C / 1.91 C / 84.8 C).
- routes.fan still draws a dangling 0.6 mm stub at each P26 pin that planned copper already joins ("fan-out lines
  without a via for U103.13 U103.8"): harmless; fan() could skip pins with planned copper.
- The pair asymmetries (CLK_FO2 +16 ps, G*_MQ/MQB) need C1405/C1406 and the MQ lines re-planned: not cheap, left.
- Figures: docs/images/ecp5/rf_corner_rf2_F.png, rf_corner_rf2_B.png, rf_u1403_p26_rf2_F.png.

### 10.8 The final integration build (output helper)

**The output-match set (docs/SIMULATION_PLAN.md 5, S2c), both channels, all four items in:**
- (1) the jack feed: 0.15 mm, 7.72 mm from the last shunt arm (y 139.78) to J?01.1's pad (the layout agent's
  OUT_FEED_W); rf_lines_by_plan now lays R?11.2 to that arm at 0.29 mm, so only the feed is 0.15 mm.
- (2) R?10, R?12 and D?01 each on its own arm straight across the line, line-side pad edge 0.28 mm from the line's
  centre (gen/placement.out_tight, OUT_ARM; gen/routes.out_arms draws the 0.55 mm 0.29 mm arms pad centre to line).
  R?12 outward and D?01 inward share the y of the old D?01 junction, so the feed length is unchanged. Before: R?12
  reached the line through D?01's pad (1.745 mm), R?10 1.15 mm.
- (3) the DNP C?16/C?17 kept (the PGA-103+ option's DC blocks: dropping them strands U?05 and L?01) with their line-side
  pad centred on the line. C?16, on the attenuator's RF2 node, lies on the side away from U?04's LE/CLK/DATA pins
  (C216 inward walled ATTA_LE in at U204.16 in gate_final); its RFIN net crosses the line on B.Cu (whole).
- (4) the pad at E96: R?10/R?12 "R 95.3 TF" (ARG02FTC95R3, C284730, thin film 1 %, 25 ppm/C, 7,236 stocked),
  R?11 "R 71.5" (FRC0402F71R5TS, C2998146, thick film 1 %, 45,376; the 0402 thin film had 18). 10.07 dB, 54 dB RL.
- build.py ERC 0, pin audit PASS (parity: only the pod's sim files); net_check 204/204, 0 problems; doc_check 0 stale.
  **Frozen: build/frozen_hw_rp3** (netlist + lib; the SNS move on U1307/U1308 kept).

**The coordinator's tap rule (every tap's line-side pad on its line), done for the post-filter node only:** R1443/R1444
(OUT TP 1 k, outward), R?07 (detector 220 ohm) and R1411/R1412 (monitor 470 ohm; inward), one a row, each POSTF pad
centred on the line; gen/routes.on_line_pads lays every OUT path's line pad to pad through same-net pads standing on it
(the taps, the DNP blocks). The detectors U203/U303 and 18 of their parts are laid where pl_out2 had them (the rules
followed the taps' far pads and scattered them; R1206 is left to the rules). **Not done** (on revb_plan / ff_legs
lines, which need re-planning): the flip-flops' loopback taps R?05/R?06 (20 ohm, on the choke's inner pad: a branch),
injection taps R?84/R?85 (330 ohm), FFQ TP R1441/R1442 (1 k, beside R?84's node pad); CLK_MON's detector tap R1429
(220 ohm, after C1433) and CLK TP R1440 (470); the GNSS samplers' D TPs R719/R819 (1 k). (REFCLK TP R124: done, below.)

**Also:** no fence via within 1.5 mm of U?04's pins 16-18 on the RF2 line (the 0.15 mm lower bottom group put one
1.11 mm from LE, just past the 1.1 mm rule: it walled ATTB_LE).

**Placements:** build/pl_final.json (gen/ at 06:20; layout agent 4's la4_p0 and la4_diag2 run on it) and
**build/pl_final2.json** (gen/ now: pl_final with C216 turned to the outer side, the only difference). No overlaps but
the four mounting holes' edge items. Thermal (THERMAL_PLACEMENT, --tset 65 --groups 4 --p-max 2.45 --p-total 9) on
pl_out2 and on pl_final: **1.43 / 1.91 / 84.8 C** (prop wash / hot day / peak), as accepted.

**Planned boards** (frozen_hw_rp3, POWER_CLASS=1):
- build/trials/gate_final/DroneChirp-ECP5.kicad_pcb (pl_final, gen/ at 06:20): `pcb_check --placement`: **"DRC
  (placement gate: planned copper only, unconnected items and track ends not counted): 1 items (1 violations, 0
  unconnected, 0 parity)"**: +5V's track at U106 pad 4 (PG, unconnected), 0.06 mm, board (60.24, 121.5); neck_clear's
  0.15 mm floor cleared the other four LDO items of gate_pw7. TRIAL: LOOP0_P whole; **LOOP1_P 2 pieces** (walled in
  at U811.19, F.Cu pocket of 226 cells (56.1, 58.6)-(58.3, 60.0)); G0_MUX_N, USB_DM, VIN_OV, G1_CK, REF_SQIN whole;
  **ATTA_LE 2 pieces** (walled in at U204.16 by C216's body); ATTB_LE, POSTF_A, POSTF_B whole.
- **build/trials/gate_final2/DroneChirp-ECP5.kicad_pcb** (pl_final2, gen/ at 06:49): `pcb_check --placement`:
  **"DRC (placement gate: planned copper only, unconnected items and track ends not counted): 0 items (0 violations, 0
  unconnected, 0 parity); 0 copper pads with no net"** (the U106 PG item gone too). TRIAL: LOOP0_P whole; **LOOP1_P 2 pieces** (U811.19, as above: the +3V3_RF hop, the power helper's); G0_MUX_N,
  USB_DM, VIN_OV, G1_CK, REF_SQIN, ATTA_LE, ATTB_LE, POSTF_A, POSTF_B, Net-(U205-RFIN) whole.
- Earlier: gate_out2 (pl_out2: the output-match set before the taps): 5 items, the power helper's five LDO items.
- As laid in both: the 0.15 mm feed and every arm are in (channel A: R210 (13.45-14.0, 136.38), R212 (13.45-14.0,
  139.78), D201 (14.575-14.0, 139.78), the feed (14.0, 139.78)-(14.0, 148.5) at 0.15 mm; channel B mirrored).
- **gate_final2 is at 0 items besides dangling track ends: build/trials/gate_final2/DroneChirp-ECP5.kicad_pcb is the
  planned board for S3b's DC re-check** (it supersedes gate_pw8's interim board). pl_final2 is the placement carried
  forward (power helper 2 adds its TPS2121 rotations, U1311/R1318/R1311, to it next).

Figure: docs/images/ecp5/output_section_match.png (both channels, top and bottom, from gate_final2).

**The remaining taps: the brief for S2d's branch models (the coordinator, 07:50: measure before re-planning; only the
branches that fail get re-planned, from the sketches below).** As planned on build/trials/gate_final2 (placement
coordinates; board = + (25, 105)); all on F.Cu over In1's ground; 0402 resistor pads 0.54 x 0.64 mm, 0402 capacitor
0.56 x 0.62, the 0603 chokes 0.88 x 0.95. "Router" copper is what the planned build's local routing laid (it may
differ in a campaign); "none" means the router joins it later.

| Tap | Line it hangs on (rate / band) | Branch as planned: path, length, width | Joins at |
|---|---|---|---|
| R205 / R305 (20 ohm loopback, to C?08 -> LOOP?_P) | FFQ_A / FFQ_B: U?01.11 -> 1.40 mm of 0.20 mm -> 0.79 mm of 0.29 mm -> C?09.1 (the 10 nF block to the balun); 5 Gb/s NRZ (eye, S21 to 7.5 GHz) | C?09.1 -> L?86.2 (the 100 nH feed choke's pad) 1.20 mm of 0.40 mm, +0.20 mm, then 1.20 mm up and 0.20 mm (0.40 mm) into R?05.2: about 2.8 mm (leg_ties) | the block's pad, through the choke's pad |
| R284 / R384 (330 ohm GNSS injection, INJ?_P) and R1441 / R1442 (1 k TP, TP_FF?_R) | FFQ_A / FFQ_B, as above | router: from inside R?05.2's pad 2.50 mm of 0.20 mm east to R?84.1, then 0.70 mm on to R14?1.1: the two share one arm at the end of R?05's (about 5.5 mm from C?09.1 in all) | R?05.2's pad |
| R206 / R306 (20 ohm loopback, LOOP?_N) | FFQB_A / FFQB_B: U?01.10, mirror of Q (C?11.1 at 0.78 mm left of the pin) | as R?05: C?11.1 -> L?89.2 -> R?06.2, about 2.8 mm of 0.40 mm | the block's pad, through the choke's pad |
| R285 / R385 (330 ohm injection, INJ?_N) | FFQB_A / FFQB_B | **router: a 0.20 mm detour of about 17 mm (A: from R285.1 (10.2, 58.85) down x 9.3 to y 67, across, up x 12.6 to (12.7, 60.1) by L289/R206) and about 46 mm (B: from R385.1 up to y 51.2, east to x 75, down to y 66.8 and back up x 65.3 to (65.3, 60.1))**. R?85.1 stands 2.4 mm beyond R?06.2 and the choke, walled off from the node: plan these whatever S2d finds | the choke/R?06 corner, by the router |
| R1429 (220 ohm detector tap, after C1433, the 100 pF block) | CLK_MON_P: U103.7 -> 1.44 mm of 0.20 mm -> 0.92 mm diagonal into R117.1 (its 100 ohm pull-down; the line ends there); the 5 GHz monitor clock (Q3) | router: R117.1 -> C1433.1, 0.85 mm of 0.20 mm (diagonal); C1433.2 -> R1429.1 pad to pad 1.0 mm (none) | the pull-down's pad (line end) |
| R1440 (470 ohm CLK TP, TP_CLK_R) | CLK_MON_N: U103.6 -> 1.54 mm of 0.20 mm -> 0.27 mm into R118.1 (pull-down; line end); 5 GHz | router: R118.1 -> R1440.1, 0.60 mm of 0.20 mm at y 67.40 | the pull-down's pad (line end) |
| R719 / R819 (1 k TP, G?_TPR) | G0_D / G1_D: In2 0.22 mm to a via 1.05 mm left of U?10.2 (D), then 1.05 mm of 0.25 mm F.Cu into D; GNSS 1.16-1.61 GHz | none. R?19.1 stands 1.0 mm above R?13.2 (the 1.8 k injection's G?_D pad), which is in line 0.89 mm left of the via (also none): the router's shortest joins are R?19.1 -> R?13.2 (0.36 mm pad gap: the two taps on one arm) and R?13.2 -> the via (about 0.4 mm) | the via's pad, by the router |

Re-plan sketches, for the branches S2d fails:
- **Flip-flop legs (R?05/R?06, R?84/R?85, R14?1):** the Q line has 1.4 mm between the pin and its block, and three taps
  plus the feed choke hang on that node. To put each tap's pad on the line, lengthen it by about 3 mm: C?09/C?11 and
  the chokes 2-3 mm down/out (the balun T?01 is fixed at y 64.1; about 1.7 mm is free above its pins), each tap standing
  across the Q line with its pad centred on it, the choke on its own short arm at the block; Q-bar the same with R?06,
  R?85 and a matching length. gen/placement.ff_legs and revb_parts (R?84/R?85, R14?1), gen/routes.leg_ties; then
  pair_skew on the planned copper and launch_check --return-vias. R?85's routing has to be planned in any case (row
  above).
- **Sampler D TPs (R?19, with R?13):** move the D via about 1.3 mm left so the F.Cu run goes via -> R?13.2 -> R?19.1 ->
  D, the two resistors turned upright with their G?_D pads centred on it. Lane 0 is blocked at x 29.4 by +3V3_DLY's
  0.6 mm track; R?14 and D-bar's planned line (G?_DB, 0.5 mm below) and the via's ground via (0.73 mm off it) move with
  it. gen/revb_plan.sampler_d, gen/placement.revb_parts.
- **CLK_MON (R1429 via C1433, R1440):** planned copper only, as R124's: P's line on from R117.1 straight into C1433.1
  (0.95 mm), N's on from R118.1 into R1440.1 (1.0 mm), and C1433.2 -> R1429.1 pad to pad; each tap the line's last node.
  gen/revb_plan.clocks.
- **R124 (REFCLK TP, REFBUF_OUT2_P, the SerDes reference clock at 312.5 MHz): done** (revb_plan.clocks step 7: U104.13
  along the pin row, up into R123.1, straight on into R124.1); gate_r124 below.

**gate_r124** (build/pl_r124.json = pl_final2 + power helper 2's three TPS2121 moves copied from pl_final.json; gen/ at
07:48, so with layout agent 4's 11.2 changes; rp3, POWER_CLASS=1): REFBUF_OUT2_P as planned, 0.20 mm: U104.13 0.76 mm
east, 1.18 mm up into R123.1, 1.02 mm on into R124.1 (rev B's planned copper 355 segments, 0 refused). `pcb_check
--placement`: **"DRC (placement gate: planned copper only, unconnected items and track ends not counted): 0 items (0
violations, 0 unconnected, 0 parity)"**. TRIAL: REFBUF_OUT2_P whole (no router copper), Net-(U104-OUT2_N),
REFBUF_TPR, ATTA_LE, ATTB_LE and LOOP1_P whole (LOOP1_P now whole: layout agent 4's fixes).
build/trials/gate_r124/DroneChirp-ECP5.kicad_pcb.

### 10.8 gate_final (the output helper's final gate; read by Layout agent 5, 07:50)

- build/trials/gate_final (pl_final, frozen_hw_rp3, POWER_CLASS=1, planned copper; 3038 s): pcb_check --placement
  **1 item, then 0**: U106 pad 3's +5V join (gen/tidy.join_isolated_pads, after neck_clear, at the line's 0.6 mm) 0.06 mm
  from pad 4. tidy.py now joins at the widest width that clears by 0.155 mm (0.40 there); the board's segment patched
  the same (.kicad_pcb.orig is the build's). neck_clear's 0.15 mm floor works (no LDO-pin items).
- TRIALs whole but LOOP1_P and ATTA_LE (2 pieces each). launch_check --in2: 3 failures, Q2's planned In2 pair, cut by a
  +2V5_SMP hop via at (66.85, 168.46) laid before the In2 via ban (fixed in code: 12.x).
- Sent to the coordinator for S3b. It lacks S3b's gate_pw8 fixes (power helper 2, section 12).

### 10.9 The power helper's result (done, 06:13)

- **All six of S3b's fixes in gen/routes.py and the schematic:** trunks by the rail's total (power_cases,
  power_amps, power_w_full: 2.0 mm above 2.5 A; hops above 1.2 A on F/B); the 0.4 mm fallback only in the 1 mm pin
  neck (_power_hop, _widen with an exact copper test _fits_x: +3V3_DLY has 29 of 121 mm under 0.6 mm, was all 113 at
  0.4); the FPGA sinks' hops (VCCA, HTX, HRX, AUX and the beads; AUXA at 0.05 A left to the router; escape_runs widens
  the rail escapes east of their last ball); vias (power_vias 2/3/4 at 1.0/2.0/2.91 A; power_stitch counts each hop's
  own); +1V2's In3 arm 5.8 mm (the +2V5_AUX escapes at +-3.2 mm), core_1v2 (R1324.1 on three vias, 1.0 mm stubs,
  R1325.1's tap at board (77.31, 89.14)); U1307.8/U1308.8 on ISNS_VCCA/ISNS_2V5 (gen/sch_power.py;
  tools/pin_audit_config.py's VCCA rows). build.py ERC 0, pin audit PASS, net_check 204/204, doc_check 0.
  Frozen netlist build/frozen_hw_rp2 (superseded by the output helper's rp3).
- **Also:** a pin halo for hop searches (DRONECHIRP_POWER_HALO, 0.86 mm; keeps the escape bands round U1001/U1505
  clear); slot keep-outs grown by w/2 + 0.37 mm for hop searches; a second neck_clear pass at the end of power_stages.
- **gate_pw7** (pl_pw3 = pl_rf3, rp2): 63 hops, 18 companion vias, 1 change short (+5V at board (56.50, 67.70), 1 of 4
  vias at 2.91 A, beside U1304). pcb_check: **5 clearance items**, all at the LDOs' fine pins (ISNS_PLL / U404 NR/SS,
  ISNS_DLY / U106.7, +5V / U106 PG, an ISNS track / a TPS7A94's pad 7 at board (90.1, 101.1)). Cause found by me:
  neck_clear read the items' own clearances in-build, before the net classes exist (about 0): floored at 0.15 mm
  (06:20, untested). TRIALs: LOOP0_P and G0_MUX_N whole; LOOP1_P still walled at U811.19 (the +3V3_RF hop passes U811
  outside the halo).
- **Its own dc.py** (gate_pw6, before the refill; S3b's is the official one): +1V2 0.54 %, +2V5_CML 0.69 %, +2V5 0.74 %,
  +3V3_RF 0.67 %, +3V3 0.87 % pass; +5V_HEAT 1.84 %, +5V 2.13 % pass on drop. **Still failing:** +5V/ISNS_5V (0.4 mm
  B.Cu for 7.2 mm under U1304 at 2.91 A, 56 C, and the single via); ISNS_5V/ISNS_HEAT necks at the TPS2121 (pours);
  VCCA likely over 1 %: most of its drop is the 0.2 mm In2 rail escape inside the ball field (rail_escapes / gen/bga,
  for the successor). gate_pw8 (from 05:43, about 06:45) joins each TPS7A94's pins 10 and 8 to 9 so dc.py sees the
  loads of VCCA, PLL, DLY, SMP: **build/trials/gate_pw8/DroneChirp-ECP5.kicad_pcb is the interim board for S3b**; the
  output helper's gate_final (10.8) supersedes it.

### 10.9t The tap helper: region 1 (the flip-flop legs), CLK_MON_P, P28 option Y (2026-11-26, 08:50-10:30; handed back)

**Read with:** CLAUDE_CODE_CHAT.md's "(tap helper)" bullets. Old copies of every file changed: build/tap1/*_before_tap.py.
Scratch models and renders: /tmp/claude-1000/-home-jason-mnt-local4TB-2TBext4-frank-stuff-mudd-Quantum-FPGA-Brain-1-Jason/e3c52126-802b-4a09-82aa-866607a7aded/scratchpad/tap/
(legmodel.py wraps sim/tap_branches.py's parts as a line with taps on it; vplan.py is the as-planned legs).

**The legs (option (a), approved), all in gen/placement.ff_legs (marked "(tap helper, 2026-11-26)"):**
- Each pin's 1.4 mm run (0.20 mm), then the 0.29 mm line OUTWARD 3.99 mm under the chip's courtyard, down 2.73 mm, into
  the DC block C?09/C?11, which lies across the balun's pin row pointing inward. Its far pad runs 2.01 mm along the row to
  the balun pin. Pin to block 8.12 mm, total 10.13 mm (was 3.88), the same on all four legs (mirror geometry).
- R?05/R?06 hang INSIDE, 1.40 mm off the chip's centre line (TAP_LOOP_DX; at 1.18 U?01.12's P26 via was refused), each
  pad centred on the line 2.55 mm from the pin. Its far pad takes an F-B via 0.40 mm below to C?08/C?10 on the bottom,
  with a ground via 0.95 mm outward. LOOP?_P/N start 2.80 mm apart. Pin 4 of the balun gets a ground via between them.
- R?84/R?85 (3.79 mm from the pin) and R14?1 (Q only, 4.77 mm) stand on the chip's side of the outward run, their line
  pad's edge on the line (centre 0.415 mm off), far ends up.
- Chokes at the outer corner (5.39 mm), outside, node pad against the corner. Q's feed (L?87/R?87/L?88/R?88) is on the
  bottom east, by a via 0.66 mm past the choke's far pad. Q-bar's is on top below its choke. A courtyard-aware search in
  ff_legs places the feeds and the bottom blocks (channel B: L389 0.4 mm lower for C825; R?90 beside L?90).
- The geometry is written to the placement JSON as "tap_hook"; gen/routes.leg_ties (+ _tap_hook, _leg_ties_hook,
  pad_of_near) lays the line (pair_lines_by_plan finds the same L; the loopback ground via shuts the diagonal), the tap
  feet inside pad+line copper, the loop vias, ground vias and feeds.
- revb_parts and ecp5_rf_parts skip region 1 when ff_legs placed it (coordinator's two skip lines).
- S2d's as-planned geometry, tap by tap: build/tap1/s2d_geometry.txt.
- Model on that geometry: loop on gives balun 310-311 mV and loopback 200-202 mV / 144-150 ps (S2d's ideal
  306 / 196 / 144). Loop off gives 372-376 mV at a 3-5 mm stub, 339 mV at 8 mm.
- Thermal (pl_tap1): prop wash 1.43 C, hot day 1.91 C, as accepted (no heater or sensor moved).

**CLK_MON_P (region 3), applied:** C1433 on R117.1's row and R1429 down from C1433.2, 0.34 mm of track at each joint
(placement.ecp5_rf_parts lay lines, revb_plan.clocks ties). sim/tap_branches.clkmon_p_tree gives -24.7 dB worst to 6 GHz
(was -15.2). R1440 untouched.

**P28 option Y (the owner's approval, the coordinator's order), schematic done, placement NOT done:**
- gen/sch_gnss.py: U712/U812 HD3SS3212 per lane:
  - A0 = LOOP?_T_P/N (from C?08/C?10; gen/sch_signal.py's tap label renamed);
  - B0 = LOOP?_P/N (the long line to U?11's B0);
  - C0 = G?_LDUM_P/N into R?20/R?21, 49.9 ohm to GND;
  - SEL = RX_SEL, OEn = GND, C?37 100 nF.
  - RX_SEL high (flight): the dummy here, the sampler at U?11.
- build.py: ERC 0, pin audit PASS. net_check 210/210 (tools/net_check_config.py: the loopback via U?12, load and
  select paths). doc_check 0 stale (POWER_BUDGET.md). Parity: only the pod's newer shared files; P27/P28 set to wip.
- **Frozen: build/frozen_hw_rp5.** pl_tap1 has no U?12 yet, so gate tap1b runs on rp4.
- **For the next helper:**
  - Place U712/U812, C?37 and R?20/R?21 on the bottom.
  - Channel A: turn C?08/C?10 horizontal and outward at y 61.7, with U712 centred under the column (court 62.22-65.71).
    BANK_A_IN's launch GND vias (13.16 / 14.85, 65.90) are then 0.16 mm off; the coordinator accepts that if DRC passes.
  - Channel B: U812 east of heater R547 (x 67.4 or more; leave R547), with a meander on the short LOOP1_T leg so each T
    pair matches within pair skew.
  - Plan the LOOP?_T ties in leg_ties.
  - Update sim/pair_skew.py's loopback rows. They end at U?11 through R?05/C?08; now they pass through U?12. Pod fix
    agent 2 has split the POD's rows in the shared file:
    - "loopback, lane N (U?01 Q to tap switch U?12)";
    - "loop line, lane N (U?12 B0 to mux U?11 B0)";
    - the THROUGH sums chain tap leg + loop line + RX.
    The ECP5 section of PAIRS_BY_BOARD needs the same split for U712/U812, or its loopback legs stop at U?12 ("not
    followed"). Not done here: tap1b is an rp4 board (no U?12), and the pod's copy is newer. Take the pod's file first
    (tools/parity_check.py --diff), add the ECP5 split, check it on the rp5 gate, then --push.
  - Then gate on rp5 with thermal and pair_skew, and rerun sim/p28_options.py (or send the geometry to S2e).
- **Mux move (ii):** held by the coordinator (S2e study sent: about +100 / +82 mm of 5 Gb/s line per lane).

**Gate tap1b** (pl_tap1 from build/la6/pl_final2_0915.json; rp4; POWER_CLASS=1; PIN_LEG_W=0.3,0.2; 37-net TRIAL incl.
LOOP*, INJ*, TP_FF*_R, U?01-R_N, DCLK_*; build/trials/tap1b), ended 10:40:
- Copper stage: 0 planned copper refused, 48 leg ties, none left.
- `pcb_check --placement --board build/trials/tap1b/DroneChirp-ECP5.kicad_pcb`: **0 items (0 violations, 0
  unconnected, 0 parity)**. Run it on the board in its trial directory; a copy without the .kicad_pro/.kicad_dru gets
  KiCad's default rules and about 1500 bogus items.
- pair_skew (build/tap1/pair_skew_tap1b.txt):
  - TX flip-flop A legs P 56.6 / N 56.5 ps, skew +0.1 ps, PASS; B legs -0.8 ps, PASS;
  - loopback lane 1: 148.6 / 148.6 ps, PASS;
  - loopback lane 0: not measured. LOOP0_P stayed in 2 pieces, walled in at U711.19 by LOOP0_N's route and G1_VT.
    That's the mux-end ordering problem LOOP1_P had at U811 before mux_lines planned its start pair; option Y's U?12
    changes that end anyway, so plan U711's B pair start as for U811.
  - CLK_FO2, TX clock lane 1 and sampler 1 output fail, not region 1.
- TRIAL: INJ0/1_P/N, TP_FFA/B_R, both U?01-R_N, LOOP0_N, LOOP1_P/N, G0_INJP/N, G1_INJP, CLK_MON_P and DCLK_AC whole.
  - G1_INJN, USB_DM_F and VIN_EN were in pieces before this change.
  - **DCLK_T: 2 pieces**, R1429.2 walled in on F (CLK_MON_N, DCLK_AC, DLY_OUT_P pads). Fix added, untested:
    revb_plan.clocks lays a DCLK_T via 0.66 mm below R1429.2, onto R1430.1 (DCLK_T, bottom). The rp5 gate checks it.
- launch_check --return-vias: 35 fast vias, 22 failures, 1 GND via unjoined. Every failure is a router via on the
  TRIAL-routed INJ?/LOOP?/G?_INJP lines. None is a planned region-1 via; the loopback F-B vias have their ground vias.
- Build log: ANTIPAD 4 below the target, 0 below the floor; GND VIA UNJOINED 21 of 37 (router vias, as above).
- Thermal: 1.43 / 1.91 C (prop wash / hot day), unchanged.
- Figure: docs/images/ecp5/tap_legs_tap1b.png (both channels, top and bottom, from tap1b).

### 10.9s The switch helper: P28 option Y's tap switches U712/U812 placed and gated (2026-11-26, 11:00-14:30; handed back)

**Read with:** CLAUDE_CODE_CHAT.md's "(switch helper)" bullets. Old copies of every file changed: build/tap2/*_before_sw.py.
Scripts and logs: build/tap2/ (make_pl_tap2.py, the thermal and model runs); scratch renders and the mini clearance
check: /tmp/claude-1000/-home-jason-mnt-local4TB-2TBext4-frank-stuff-mudd-Quantum-FPGA-Brain-1-Jason/e3c52126-802b-4a09-82aa-866607a7aded/scratchpad/sw/.

**Netlist: build/frozen_hw_rp6 (supersedes rp5).** U?12's channel is wired P/N-swapped, as the pod's (gen/sch_gnss.py):
A0p/B0p/C0p carry LOOP?_T_N / LOOP?_N / G?_LDUM_N, A0n/B0n/C0n the P side. On the bottom the mirrored part puts A0p
0.5 mm west of A0n in the only turn (270) that faces its A pins to the blocks, so unswapped the T legs must cross. The
part is two identical pass gates: electrically the same. tools/net_check_config.py follows (U?12 pins 4/18/14 for Q).
build.py: ERC 0, pin audit PASS; net_check 210/210; doc_check 0 stale (sim/power_budget.py now says HD3SS3212 x4: the
build had regenerated POWER_BUDGET.md with x2). Parity fails only on the pod's newer docs/THERMAL.md and em_lib's
queue file.

**Placement: build/pl_tap2.json** (build/tap2/make_pl_tap2.py = pl_tap1 + gen/placement.ff_legs re-run; its new
switch() and the constants SW_*):
- The blocks C?08/C?10 in one row 0.75 mm below the loopback vias (y 61.83), node pad under its via, T pad east (Q's
  outward, Q-bar's inward). The balun's pin-4 ground via moves up between the taps' far pads (xc, 60.68): the row is
  where it was.
- U712 at (17.23, 64.49), U812 at (70.08, 64.49), both turned 270 on the bottom, A pins up.
  - U712 sits where the two T legs are equal (A0n/A0p equally far from the T pads): 2.66 / 2.66 mm, no meander.
  - U812 sits just east of the heater R547 (not moved); the P leg runs a U east along the row first: 3.51 / 3.51 mm.
  - Lane 0's B pins clear BANK_A_IN's launch ground vias (14.84, 65.90) by 0.31 mm (the old "centred under the
    column" layout put the B pins on them, and its P leg walled VCC in).
- VCC: one run lower than the T runs, east under the row to C?37 in the row east of Q's block; C?37's ground via inside
  the hook (lane 0) or outside Q's down-run (lane 1). SEL: a 1.2 mm stub east, the router's from there. R?20/R?21 lie
  below C0n/C0p (west one pointing west, east one east), clear of the B pins' way south; their ground vias are the
  passives' ground-via stage's. The B pins: a 0.6 mm stub south each.
- All of that copper is in the JSON ("tap_hook" -> "sw") and routes.leg_ties lays it.
- The Q feeds' bottom parts were searched again round the switch (L288, R288; L387, L388, R387, R388):
  - ff_legs' search now treats through-hole parts as obstacles on both sides (it had put L388 over J1405's legs) and
    keeps 1 mm off the board's edge;
  - when the last stage can't stand side by side (lane 0), R?88 lies under the stage's node, L?88 under it;
  - routes.leg_ties joins each feed node as a spanning tree (the nearest-first chain had left a long tie back).
- Placement check: 0 problems, 0 courtyard overlaps (through-hole parts counted on both sides).

**The loop lines' ends** (revb_plan.mux_lines, both lanes; "loop starts"):
- U711 (lane 0, as U811's): LOOP0_N and LOOP0_P drop and turn south-west on the top to a via each, 1.25 mm or more
  west of Q2's In2 line (launch_check --in2), one ground via within 1 mm of both (under the pins the bottom is the
  heater R533's pad and In2 carries Q2). Gate tap1b had LOOP0_P walled in at U711.19: now whole.
- U712 / U812: each B pin (19 = LOOP?_N, 18 = LOOP?_P) to a via of its own, N's south-west, P's further south; ground
  vias within 1 mm, below y 67.2 where In2 is ground again (In2 has the +2V5_CML pour over the flip-flops to y 67.0).
  Gate sw2 had only stubs there: N routed first and walled P in on both lanes.
- (13:45) Each leg is named by its pin's net (revb_plan.pin_net reads DRONECHIRP_HW_FROZEN's netlist): rp8 (the swap
  helper's) wires U?11's channel P/N-swapped, so U711/U811 pin 18 is P there. Under rp8 the lane-1 G1_MQ / G1_MQB
  crossing in mux_lines is skipped (drawn for the unswapped pins; rp8 makes that pair straight): the swap helper's or
  the router's. Under rp6 / rp7 the copper is identical to gate sw4's (checked).

**sim/pair_skew.py (shared, pushed after the gate):** the ECP5 loopback rows split at U?12 ("loopback, lane N (U?01 Q to
tap switch U?12)", "loop line, lane N (U?12 B0 to mux U?11 B0)"); the THROUGH sums chain tap leg + loop line + RX.

**Gates (tools/trial_run.sh, pl_tap2, build/frozen_hw_rp6, POWER_CLASS=1, PIN_LEG_W=0.3,0.2; tap1b's 37 TRIAL nets
+ LOOP?_T_P/N, G?_LDUM_P/N, RX_SEL):**
- sw1: stopped (the Q feed's re-search had put L388 over J1405's legs on the bottom: through-hole parts now count).
- sw2: leg ties 66, none left; pcb_check --placement 0 items; LOOP0_P and LOOP1_P walled at U?12.18 (fixed: the loop
  starts above).
- **sw3 (build/trials/sw3):**
  - copper stage: 62 leg ties, none left; rev B copper 371 segments / 147 vias, 0 refused;
  - `pcb_check --placement --board build/trials/sw3/DroneChirp-ECP5.kicad_pcb`: **0 items** (0 violations, 0
    unconnected, 0 parity);
  - TRIAL: LOOP0_P/N and LOOP1_P/N whole (tap1b: LOOP0_P in pieces), LOOP?_T, G?_LDUM whole by plan, **DCLK_T whole**
    (the tap helper's planned via onto R1430.1 works), RX_SEL joined at U712.9 and U812.9 (its one piece left is at
    U811.9, walled by G1_INJN / G1_MQ's pads: not this change). CLK_S1_P, G1_INJN, USB_DM_F, VIN_EN in pieces, as
    tap1b;
  - pair_skew (build/tap2/pair_skew_sw3.txt): tap legs lane 0 49.0 / 49.0 ps (4.61 mm each), skew +0.0 ps; lane 1
    54.2 / 54.0 ps, +0.2 ps; PASS (limit 4.0). TX legs A +0.0, B -0.8 ps, PASS. Loop lines (router, then tune): lane 0
    34.3 / 34.3 mm, -0.0 ps nominal but [-5.1, +6.3] over the eps corners (P 31.3 mm inner, N 12.9: FAIL on the
    range), lane 1 19.2 / 19.3 mm, -0.0 [-0.1, +0.1] PASS. The THROUGH sums need the RX pairs (not routed here);
  - launch_check --return-vias: the U711 vias and both P vias at U?12 pass; **the two N vias at U?12 were GND VIA
    UNJOINED** (their returns sat inside In2's +2V5_CML pour). Every other failure is a router via (TRIAL lines), as in
    tap1b. launch_check --in2: 12 failures, all Q2 / Q2_N's TRIAL-routed In2 lines by U103 (tap1b: 11, the same
    lines); none near this change.
- **sw4 (build/trials/sw4), the gate: PASS.** (The N vias' return vias moved below y 67.2; the board also carries
  layout agent 7's clock-skew helper's revb_plan edits of 13:35.)
  - copper stage: 62 leg ties, none left; rev B copper 385 segments / 148 vias, 0 refused;
  - `pcb_check --placement --board build/trials/sw4/DroneChirp-ECP5.kicad_pcb`: **0 items** (0 violations, 0
    unconnected, 0 parity) (build/tap2/pcb_check_sw4.txt);
  - TRIAL: LOOP0_P/N, LOOP1_P/N, DCLK_T whole; LOOP?_T, G?_LDUM whole by plan;
  - pair_skew (build/tap2/pair_skew_sw4.txt): tap legs 49.0 / 49.0 ps (+0.0) and 54.2 / 54.0 ps (+0.2), PASS; TX legs
    +0.0 / -0.8 ps, PASS; loop lines as sw3 (lane 0 fails the eps range, lane 1 passes);
  - launch_check --return-vias (build/tap2/launch_rv_sw4.txt): no planned via fails (U711's, U?12's, the taps' F-B
    vias). 23 failures, all router vias on TRIAL lines (tap1b: 22), plus G1_MQ's mux_lines via, which is unjoined on
    In2 here as in tap1b.
- Thermal unchanged (no heater or sensor moved): 1.43 / 1.91 C single-h (the accepted model, build/tap2/
  thermal_tap2_single_h.txt); today's cover model 1.31 / 2.75 C on pl_tap1 and pl_tap2 alike.
- Figure: docs/images/ecp5/tap_switch_gate.png (both switches on the bottom, U711's start on the top).

**Model (sim/p28_options.py on this board's option-Y geometry; build/tap2/p28/, run from the pod's repo for the TI
HD3SS3212 model with build/tap2/p28/run_p28.py):** T leg 2.66 mm (lane 0) / 3.51 mm (lane 1), dummy line 1.15 mm,
49.9 ohm, loop line 34.3 / 19.2 mm (sw3, after tune); per lane:

| | state difference | mean shift | flight ripple A/B/C/D | balun eye | loopback eye | sampler eye |
|---|---:|---:|---|---:|---:|---:|
| Y, lane 0 | 0.32 dB | 0.11 dB | 3.28 / 3.02 / 4.88 / 5.66 dB | 296.6 mV | 182.0 mV, 118.8 ps | 503.9 mV, 175.0 ps |
| Y, lane 1 | 0.43 dB | 0.13 dB | 3.28 / 3.03 / 4.86 / 5.69 dB | 296.9 mV | 186.6 mV, 118.8 ps | 485.6 mV, 175.0 ps |
| Z (today), lane 0 / 1 | 2.57 / 3.16 dB | 1.60 / 1.71 dB | | 209.5 / 217.7 mV | | |

The loopback eye is asked for 150 mV and 60 ps; every eye passes. S2e's estimate for Y was 0.26-0.39 dB, shift at most
0.16 dB, balun about 300 mV. Figure: docs/images/ecp5/p28_ecp5_tap2.png (both boards' curves; the ECP5's from the
lane-1 run). The pod's serdes_eye.RX picks pair_skew rows by index and the pod's row split moved them: the wrapper
looks them up by name (the shared files are untouched; reported to the coordinator). The first runs overwrote the
pod's docs/images/sim/p28_options.png (its plot() calls fig.savefig, which the wrapper did not yet catch); it was made
again from S2e's default inputs, whose JSON matched build/p28_options.json of 09:43 exactly.

**Open:**
- Layout agent 7: the next pass on rp6 and pl_tap2 (not rp5: rp5's U?12 pins are unswapped).
- Lane 0's loop line: route the pair on the same layers (sw3's TRIAL route put P on In2/In3 and N mostly on F, so the
  tuned pair fails pair_skew's eps range); RX_SEL at U811.9 is walled by lane 1's G1_INJN / G1_MQ pads.
- The pod's serdes_eye.RX index (above) wants a fix in the shared file by whoever owns it.

### 10.10 Where it stopped (2026-11-26, 06:25; context long, handed back)

**Still running:** build/trials/gate_pw8 (the power helper's, about 06:45: the interim board for S3b); the output
helper (the output-match set, the tap rule, frozen_hw_rp3, then the final integration build gate_final, recorded in
10.8). Nothing of mine runs.

**Open, in order:**
1. gate_final (10.8) at 0 items (the LDO items should go with neck_clear's 0.15 mm floor; the two router fixes of
   10.6b and that floor are untested until then), then its path to the coordinator for S3b.
2. The walls still known on planned copper: LOOP1_P (U811.19, +3V3_RF hop), G1_INJP/N, G0_INJP/N, CLK_S1_P (10.7),
   MUX_ILM (U1304.10), HMUX_SS (U1311.11), USB_DM_F (U1202.7), VIN_F (U1301.2/3, R1303.1), PMCU_SCL at U407.45;
   +5V/ISNS_5V current at U1304 and VCCA's ball-field escape (10.9). Use diag-style trials
   (DRONECHIRP_TRIAL=NET,...) to confirm each fix in one planned build.
3. A 10-seed first-pass campaign on the final placement (10.5 step 4), compared with r1's 120/121 and r1p's 140/143,
   with route_fails.py by region; then the postage stamps (10.4) for whatever fails in every seed.
4. If tens of nets stay in pieces after 2-3: the evidence for an 8-layer stack goes to the coordinator (a stack change
   is ask-first; CLAUDE_PCB.md 46: 4 to 6 layers took 31-37 to 10-12). DIG_IN3=none bought nothing (8.5), so In3's
   digital +3V3 pour is not the wall.
5. The pair router stays off until its hug is fixed (10.6); tune.py and pair_skew --gate after the route.

## 11. Layout agent 4 (2026-11-26, from 06:18; handed back about 07:15)

**Read with:** CLAUDE_CODE_CHAT.md "Layout agent 4".

### 11.1 New tools
- **Postage stamps:** gen/stamps.py (DRONECHIRP_STAMPS=<dir>), hooked into routing.Router.route_net's failure branches.
  - Each failure writes one JSON: the grid round the failed piece for the failing width class, every cell's owner
    (net and pad / planned / routed), the explored cells, the start and goal cells, and the via spots.
  - Each failure also prints a "STAMP <net>" line naming the walls.
  - A net keeps its last 6 captures.
  - Turned on by: trial_run.sh (always) and route_campaign.sh (DRONECHIRP_STAMPS_ON=1, into s<k>/stamps).
  - Read with tools/route_stamps.py: `render <dir> <png dir> [--log LOG] [--nets ...]` and
    `walls <campaign dir> [--min-seeds N]`.
- **tools/route_view.py BOARD X0 Y0 X1 Y1 OUT.png [--layers F,B] [--hl NET,...] [--labels]** draws a board window's
  copper layer by layer.
- **tools/route_l8tree.py** builds the 8-layer TRIAL tree in build/l8/tree:
  - gen/ and tools/ are copied and rewritten; the rest of the repo is linked.
  - Router layers 4 and 5 are In4 and In5; the ground planes are In1 and In6.
  - The new layers take their inner neighbours' layer costs and get no fill.
  - The stack is assumed: JLCPCB's 8-layer table isn't public (docs/TO_FETCH.md). F/In1 and In6/B are
    0.2104 mm 7628, as on the 6-layer board.

### 11.2 Code changes (gen/routes.py unless said; old copies build/la4/routes_before_la4.py, build/routing_before_la4.py)
- **FAST_F (DRONECHIRP_FAST_F, default 1):** the coordinator's via rule (S1b: an F-to-In2 via is -17.5 dB at 5 GHz).
  - The router-laid parts of the 22 F-side 5 GHz nets route F only without vias.
  - Where a pad is on B, they route on F and B with through vias only; no inner layer is ever used.
  - Q0, Q2 and CLK_SM stay on In2 (IN2_FIRST) until S1b's f2in2_ap: -21 dB or better keeps In2 with an antipad rule.
- **DRONECHIRP_IN2_OUTER=NET,...** is option (b): those IN2_FIRST legs route on F/B only.
  - CLK_SM needs no plan change: its planned vias serve either way.
  - Q2's planned In2 start would need revb_plan.clocks changed.
  - There is no F-only corridor for Q0/Q2: the power class's F and B trunks cross both paths
    (build/la4/clk_F.png, clk_B.png).
- **The G-chain In2 crossings' track keep-out is In3 only, not B.** In3's fill and In4's solid ground lie between,
  so B is shielded. This frees CLK_S1_P's R1407.1.
- **local_first leaves LOOP0/LOOP1's legs (PAIR_LEGS) to the baseband pass.** LOOP1_N, laid alone, walled LOOP1_P
  in at U811.19.
- **PIN_VIAS_AUTO:** a searched via laid before the power stages for U1304.10/.11, U1311.11, U1202.7, R713.1, R813.1
  and R814.1. Look for its "PIN VIA" / "PIN VIA REFUSED" lines.
- **PIN_LEGS:** U1301.2 (VIN_F) is tied to R1303.1 at 0.3 mm before U1301's local nets ("PIN LEG").
- **Untested in a build until la4_diag2 ends.**

### 11.3 Findings (la4_diag1: the walls alone on pl_final, stamps in docs/images/ecp5/stamps/diag1/)
- **Whole now:** LOOP0_P, G0_MUX_N, G0_INJN, VIN_OV, PMCU_SCL and PMCU_SDA.
- **Walled:** LOOP1_P, CLK_S1_P, G1_INJP/N, G0_INJP, MUX_ILM, HMUX_SS, USB_DM_F and VIN_F. Each one's walls are in
  the chat log. The fixes in 11.2 address each.
- **The sampler area's via spots:** IN2_VIA_KEEP (1.2 mm round every In2 50 ohm line), the pads' 0.385 mm no-via and
  the drills' hole-to-hole together leave almost none. Q2's planned In2 leg is one of the bans by R813/R814.
- **G0_INJP:** the +3V3_DLY power hop runs in front of R713.1, below the pin halo's reach. This is open if
  PIN_VIAS_AUTO finds no spot there.

### 11.4 The coordinator's other request, done
The pod's as-laid rows A/B are in build/as_laid_fit.json.
- make_rows_revb and build.py ran: ERC 0, pin audit PASS. Parity fails only on the pod's em_lib queue file.
- BOM diff: 52 values in rows A/B, no footprint change (build/la4/bom_diff_fit.txt).
- --sync-values refuses the installed c3 board, which is older than the P26 parts.
- New frozen netlist: build/frozen_hw_rp4, with connectivity identical to rp3.

### 11.5 Still running at the hand-back (each with a pid file; stop with kill -- -$(cat .../pid))
| run | what | read |
|---|---|---|
| build/campaign/la4_p0/s1-s10 | the 10-seed first pass on pl_final (frozen_hw_rp3, the kept settings, POWER_CLASS=1, FIRST_ONLY, SNAP, STAMPS_ON; before 11.2's changes), from 06:24/06:31, about 2 h | "in pieces before the repair"; `tools/route_stamps.py walls build/campaign/la4_p0` for the nets failing in every seed; route_fails.py by region |
| build/l8/p1/s1 | the 8-layer first pass, seed 1, the same settings, tree from 06:30 code | its count against la4_p0's seed 1 |
| build/trials/la4_diag2 | 11.2's fixes: the walls and their neighbours alone (pl_final, frozen_hw_rp4) | the TRIAL, PIN VIA and PIN LEG lines |
| build/trials/gate_final | the output helper's (pl_final, rp3): its pcb_check goes in 10.8 | |

### 11.6 Next, in order
1. Read gate_final's pcb_check; send the coordinator its path for S3b once it's at 0 items.
2. Read la4_diag2. Keep each fix that clears its wall, and revert any that walls a neighbour.
3. Read la4_p0:
   - its counts against r1p's 140/143;
   - `route_stamps.py walls build/campaign/la4_p0` and render the stamps of the always-failing nets;
   - fix their causes in placement or plan.
4. Compare l8 seed 1 against la4_p0's seed 1. If tens of nets still fail on 6 layers:
   - run 3-4 more 8-layer seeds;
   - estimate the cost: board_info.PCB_MODEL scaled for 8 layers until a cart quote;
   - estimate the thermal effect: sim/thermal.sheet with two more 15 um layers at fr ~0.15 and the centre bridge
     at ~0.1;
   - send the coordinator the evidence. Adopting 8 layers needs approval.
5. Rerun the first pass with 11.2's changes and frozen_hw_rp4 (FAST_F on). Then the full campaigns with
   frozen_hw_rp4, which carries the new filter values.

## 12. Layout agent 5 (2026-11-26, from about 07:20; handed back early, mid-run)

**Read with:** CLAUDE_CODE_CHAT.md, the bullets starting "(Layout agent 5)" and "(power helper 2)".

### 12.1 Done
- **gate_final (10.8): 0 items** after one fix. gen/tidy.join_isolated_pads now joins at the widest width that clears
  other nets by 0.155 mm; the board's one segment was patched to match (.orig kept). The path went to the coordinator,
  who is holding S3b for power helper 2's board.
- **The In2 via ban by via size (gen/routes.py; DRONECHIRP_IN2_BAN_V5, default 1).** The measured In3 knockout is the
  drill radius + 0.2 mm (RF class + 0.25). The router's In3 via grids are banned at 1.065 mm (svia) and 1.165 mm (via).
  _via_free and the PAD_VIAS_ALL test call in2_via_ok, exact by via size and class, against every registered In2 line
  (the power stage runs before the bans; that's what caused gate_final's 3 --in2 failures on Q2). GND vias are exempt.
  **Untested in a build:** la5_in2 tests it.
- **The antipad rule (gen/antipads.py, from gen/board.py after rule_areas):** see the chat log. Radii are
  DRONECHIRP_ANTIPAD_R 0.6 and _IN4 0.7, waiting on S1b's final sizes. On the c3 copy the fills keep exactly 0.6/0.7 mm,
  and --in2 gives 27 failures with and without the antipads. tools/launch_check.py (shared, pushed) treats the line's
  own and its pair partner's ANTIPAD holes as its own. Open question to the coordinator: Q2's planned vias are joined
  F+In2+B, so they get none.
- **Cores:** la4_p0 s6-s10 stopped (coordinator). s1-s5 are the baseline against r1p's 140/143.

### 12.2 Running at the hand-back (stop with kill -- -$(cat .../pid))
| run | what | read |
|---|---|---|
| build/campaign/la4_p0/s1-s5 | first pass, pre-11.2 code, about 08:30 | counts against 140/143; `tools/route_stamps.py walls build/campaign/la4_p0` |
| build/l8/p1/s1 | 8-layer trial seed 1 | against la4_p0 s1 |
| build/trials/la4_diag2 | agent 4's 11.2 fixes alone (pl_final, rp4) | TRIAL / PIN VIA / PIN LEG lines; partial so far: PIN VIA found for U1304.10, U1311.11, R713.1, R813.1; refused U1304.11, U1202.7, R814.1; PIN LEG U1301.2 FAILED; VIN_OV/VIN_EN/OV_TOP stamped walled (VIN_OV was whole in diag1: suspect PIN_LEGS) |
| build/trials/gate_final2 | the output helper's: pl_final2 (C216 turned) | its TRIALs: ATTA_LE now whole, only LOOP1_P in pieces. Run pcb_check --placement; if 0, pl_final2 is the campaign placement |
| build/trials/la5_in2 | pl_final2, rp4, POWER_CLASS=1: la4_diag2's TRIAL list + Q2/Q2_N + ATTA_LE, with 12.1's code | against la4_diag2; launch_check --in2 and --return-vias on it; the ANTIPAD lines |
| power helper 2 (an agent; its builds build/trials/pw2_<k>) | S3b's gate_pw8 fixes + the 40 C fault widths in the power stage | its CLAUDE_CODE_CHAT bullets; its clean board's path goes to the coordinator for S3b |

### 12.3 Next, in order
1. la4_diag2 against la5_in2: keep each fix that clears its wall and revert any that walls a neighbour (VIN_* / PIN_LEGS first).
2. gate_final2's pcb_check; power helper 2's board to the coordinator once clean.
3. la4_p0's counts and walls (§11.6 step 3). The l8 comparison (§11.6 step 4: cost via mfg/cost_estimate.py with
   PCB_LAYERS 8 and PCB_MODEL scaled; thermal via sim/thermal.sheet with two 15 um layers at fr 0.15, centre bridge 0.1).
4. A first pass on pl_final2 + rp4 with all of this (FAST_F on), then the full campaigns (§10.5 step 4).

### 12.4 The coordinator's answers at the hand-back (to do)
1. **Widen the router's via ban for the fast nets** (IN2_FIRST + the SerDes nets, about 22) to 1.39 mm from another
   net's In2 line (a full 0.6 mm hole), rather than shrinking holes; keep antipads.py's shrink as the fallback and report
   the shrunk-hole count per build (target 0). **Not done.** One way: give those nets their own router via class (a CLS
   entry marked at 1.39 in in2_via_bans) or test them exactly at via placement in routing.route_net.
2. Keep the pair-partner exemption in --in2 (done).
3. **Holes on every plane or fill layer a fast via passes without joining** (Q2's F+In2+B vias: In3, In4). **Done**
   in gen/antipads.py (DRONECHIRP_ANTIPAD_SPAN=all, the default; "outside" = the stub layers only). As literally
   applied this also holes In1 under an F+In2 via: confirm with the coordinator. Untested since this edit.
4. S1b's final radii come with f2in2_ap8 (set DRONECHIRP_ANTIPAD_R / _IN4).

## 13. Layout agent 6 (2026-11-26, from about 07:40; updated as results land)

**Read with:** CLAUDE_CODE_CHAT.md, the bullets starting "(Layout agent 6)". Old copies of the files changed:
build/la6/*_before_la6.py.

### 13.1 Done
- **The antipad span (gen/antipads.py, the coordinator's answer (b)):** DRONECHIRP_ANTIPAD_SPAN now defaults to
  "branch". Holes go on the stub layers past the joined span (F+In2: In3, In4, B; B+In2: In1, F). Within the span a
  layer is holed only where the barrel carries a branch beyond the line layer: a via joined on F, In2 and B (Q2's) gets
  In3/In4 holes; In1 in the main F-to-In2 transition stays standard. "outside" = stub only, "all" = agent 5's (withdrawn).
- **Radii (the coordinator, 08:00, from S1b's final runs):** target DRONECHIRP_ANTIPAD_R 0.8 mm (_IN4 0.9), floor
  DRONECHIRP_ANTIPAD_R_MIN 0.6 (_MIN_IN4 0.7). A hole shrinks toward the floor only where the target would cut a
  neighbouring track's reference: other nets' In2 50 ohm lines (In1/In3, out to 0.77 mm) and the other RF-class,
  fast and FAST_F nets' F tracks (In1) and B tracks (In4), out to w/2 + 3w. A hole that would need less than the floor
  is laid at the floor and counted.
- **Two counts per build:** "ANTIPAD SHRUNK: n below the target (informational); BELOW FLOOR ...: k (target 0)" with
  the list, and gen/board.py's "antipads:" line ends "n holes below the target, k below the floor". On gate_final2's
  board (planned): 2 vias (Q2/Q2_N, F+In2+B), In3 0.80 + In4 0.90 each, 0 shrunk, 0 below the floor.
- **The fast-net via ban (the coordinator's answer (a); DRONECHIRP_FAST_VIA_BAN, default 1):** the vias of the fast nets
  (IN2_FIRST plus the nets on the FPGA's SerDes balls, the set antipads.fast_nets covers) stand
  IN2_REACH + ANTIPAD_R_MIN + 0.02 = 1.39 mm from every other pair's In2 50 ohm line (sized for the floor).
  - In the router: routing.Router.own_via_guard calls a per-net hook (R.via_ban_of = routes.fast_via_cells), so the ban
    holds only while a fast net routes. Cached per pair, rebuilt when a line is registered.
  - Exact placements (_via_free): in2_via_ok uses the wider need for a fast net against other pairs' lines.
  - in2_line_keepout now records each line's net (R.in2_line_net); the planned lines pass revb_plan's net name.
  - The build prints "copper: N fast nets' vias kept 1.39 mm ..." once, with the list.
  - **Untested in a build** until the first pass on pl_final2.

- **Ground vias and the holes (the coordinator's rules (a)-(c), 08:40):**
  - **Measured (KiCad 10's filler, c3 copy, Q0_N's via with its GND via 0.618 mm off):** a ground via joins a fill
    layer only if its CENTRE is outside the no-fill hole. With the centre 0.05 mm outside, the fill is solid round it.
    With the centre 0.05 mm inside, the ring is dropped and the fill backs off the drill by about 0.35 mm: not joined,
    however much the pad overlaps. So S1b's 0.45 mm via at 0.85 mm is NOT joined to a 0.9 mm In4 hole as built.
  - (a) routes.return_vias: a fast via joined on In2/In3 counts a ground via only 0.85-1.0 mm out, and a new 0.3 mm
    one is tried at 0.95, 1.0, 0.9, 0.85 mm. With no spot and a ground via already within 1.0 mm, rule (b) takes it.
  - (b) antipads.add: per fast via, the ground via within 1.0 mm needing least shrink. Every In1/In3/In4 hole
    (its own or a neighbour's) shrinks to min(d + r_pad - 0.15, d - 0.05) for it (GND_OVERLAP, GND_CENTRE_OUT).
    Counted in "shrunk"; below the floor it is laid at the floor and counted below the floor. Fast vias with no
    ground via within 1.0 mm are listed.
  - (c) antipads.gnd_check, from board.py's refill_only after the final fill: "GND VIA UNJOINED: n of m fast vias".
    It covers fast_nets plus launch_check --return-vias's pair legs and injection lines (read by the system Python,
    since pair_skew needs numpy). It samples each GND via within 1.0 mm on In1, In3, In4.
  - On the c3 copy (old routing, no return vias): 36 holed vias; 11 shrunk; 7 below the floor; 29 with no ground via
    within 1.0. UNJOINED 114 of 131. A first-pass number for the new code comes from the next build.
- **Tried and reverted (la6_t1):** PIN_LEGS at 0.3/0.2/0.15 mm (laid at 0.2: VIN_F whole, but VIN_EN and VIN_OV 3
  pieces each: the leg runs between the EN divider and U1301.6); PIN_VIAS_AUTO's finer second pass (no spot found for
  U1202.7, R814.1, U1304.11). Both back as before (PIN_LEGS 0.3, which lays nothing).
- **Applied (after S1b's q2_abut_ap1):** build/la6/q2_abut.patch in revb_plan.clock_vias. R113/R114's line pads
  abut the Q2 via rings on B (0.5 mm centre to centre, no stub; R114 west of P's, R113 east of N's).
- **Q2_GND moved 0.1 mm west** (revb_plan.clock_vias, board (42.20, 65.33)). At 0.72 mm from N's via its centre was
  inside N's holes, so it joined neither In3 nor In4 (la6_t2: N's In4 "needs 0.67", below the floor). Now it is
  0.996 mm from P's (P's holes whole) and 0.80 from N's (N's shrink to 0.75); 0.39 mm from N's F escape, 0.24 from C126
  on B. SM_GND (0.72 from CLK_SM_N's via) is the same case; read it in the first full build's ANTIPAD lines.
- **U1301.2's leg as a fixed path (routes.PIN_PATHS, DRONECHIRP_PIN_PATHS default 1), on pl_final2's own rows:**
  pin -> 0.76 mm west -> 1.15 mm north (0.23 from pin 1's tip) -> west 0.33 mm north of R1304/R1303 -> down into
  R1303.1, 0.2 mm, checked exactly before it is laid. la6_t3: "PIN PATH ... laid". pl_la6a's row shift is withdrawn
  (la6_t2: VIN_F whole, but OV_TOP's line then crossed VIN_EN's at the pins: VIN_OV and VIN_EN 3 pieces each).
  - la6_t3's TRIAL: VIN_F whole, but VIN_OV and VIN_EN still 3 pieces. Their stamps show the cause: both were in the
    Power_VIN class (the "VIN_" prefix: 0.2 mm clearance, the vin width ladder). The path now holds the north loop
    VIN_EN used in la5_in2, and a "mid2" line can't pass the 0.61 mm between the divider rows.
  - **Fix (untested):** gen/project.py's Power_VIN pattern and routes.VIN_RE name the input path explicitly
    (VIN_F, VIN_CD, VIN_DVDT, VIN_RAW, +VIN*). VIN_EN and VIN_OV, the divider taps (a few volts, microamps), become
    signals (0.15 mm). Old copy: build/la6/project_before_la6.py. The next trial or first pass on pl_final2 should show
    VIN_F, VIN_EN, VIN_OV and OV_TOP all whole; if not, set DRONECHIRP_PIN_PATHS=0 (VIN_F then fails alone, as in
    la5_in2).

### 13.2 Running at the hand-back (about 10:55)
None of mine. la6_p0 s1-s5 and l8/p1 s2-s3 ended (FIRST_ONLY); la6_t1 ended; la6_t2 and la6_t3 stopped after their
TRIALs were read.

### 13.3 Findings
- **la4_diag2 against la5_in2:** identical on the 21 shared nets. Whole in both: LOOP1_P, G1_INJP, G0_INJP, MUX_ILM,
  HMUX_SS, VIN_OV, VIN_EN, OV_TOP (11.2's fixes kept; none walls a neighbour). In pieces in both: CLK_S1_P (R1407.1 on
  B, no through-via spot under the G-chain In2 lines), G1_INJN (R814.1 boxed), USB_DM_F (FT_REF crosses its way to its
  planned via), VIN_F (U1301.2/3 and R1303.1 caged). la5_in2 only: Q2_N at C304.1 (the output helper's planned
  "B CLK -" line is left to the router). Stamps: docs/images/ecp5/stamps/diag2/.
- **la4_p0 (pl_final, pre-11.2 code, rp3, first pass):** 146 / 142 / 155 / 142 / 140 in pieces before the repair
  (mean 145) against r1p's 140 / 143: no gain from the placement work.
- **8 layers against 6, the same code (06:30) and settings, pl_out7:** l8/p1 s1-s3 109 / 105 / 108 (mean 107.3)
  against la4_p0 s1-s3 146 / 142 / 155 (147.7): -40, -27 %, in every seed. Cost and heat below. Sent to the
  coordinator, whose decision it is.
- **la6_p0 (6 layers, this session's code, pl_la6a, rp4):** 127 / 133 / 131 / 127 / 133 (mean 130) against la4_p0's
  145. 104 nets fail in every seed (la4_p0: 115).
  - 36 cleared, among them LOOP1_P, LOOP0_N, MUX_ILM, HMUX_SS, VIN_F, OV_TOP, Q0, REFBUF_SEL and SDRAM_DQ0.
  - About 25 new: VIN_EN/VIN_OV (the withdrawn row shift), HEAT1/2/4_I, MON_*, SDRAM_A10/A12, ETH_RXD3 and others.
  - Scaled by the same -27 %, 8 layers on this code would be about 95.
- **8 layers, cost and heat (for the coordinator's decision; not adopted):**
  - Bare boards, 5 off, board_info.PCB_MODEL scaled x1.3-1.6 for 8 layers (JLC's 8-layer table isn't public):
    68-210 USD on 6 layers against 88-253 (x1.3) or 109-297 (x1.6) on 8, so +20 to +87 USD an order.
    mfg/cost_estimate.py itself times out at 300 s (the parts lookups).
  - Thermal (sim/thermal.py through a wrapper, build/la6/thermal_6L.txt / thermal_8L.txt, pl_final2; two 15.2 um
    layers at fr 0.15, 0.1 on the centre bridge): one loop +0.17 W (lab) to +0.32 W (flight, no cover); spread -0.7 to
    -1.0 C; self-heating -0.6 to -1.1 C. Four loops: +0.05 to +0.32 W. Small, and slightly favourable for the spread.
- **la4_p0's always-failing nets:** 115 nets fail in all 5 seeds' first pass (scratch list from the FIRST PASS lines).
  The rails (+3V3, GND and others) are among them, joined later by the pours. The walls per net are in
  build/la6/la4_p0_walls.txt (route_stamps walls --min-seeds 5). Seen every seed:
  - USB_DM_F at U1202.7 (FT_REF);
  - VIN_F at U1301.2 (fixed by pl_la6a);
  - UART_RX at U1001.F16 (keep-out 16 on F/In2/B; In3 boxed by ETH_TXD3's and +2V5_AUX's planned tracks);
  - VCCA_PG at U1307.4;
  - VBUS at J1201;
  - TRIG_J at R1437.2;
  - TP_CLK_R at C1458.1;
  - THERM_N at U407.23.
- **The 101 signal nets failing in every la4_p0 seed** (build/la6/la4_p0_walls.txt, each seed's walls):
  - 18 start at an FPGA ball: EMMC_CMD, ETH_*, TELEM_*, SDRAM_DQ0/DQ5, LED0, UART_RX, PPS_*, REF_MON_P/N, JTAG_TCK.
    Most are "keep-out 16" on F/In2/B with In3 boxed by planned escapes. These are escape-plan holes, not router
    luck.
  - 9 run out of search budget or have no start cell.
  - 67 have other nets' routed copper among their walls, and for 25 it is the first wall. A rip-up with memory
    (negotiated congestion) would reach these; the present repair rips nothing it cannot re-lay (0-2 nets a run).
  - The rest are boxed by pads and planned copper at one part. The clock/RF corner: U104 OUT0/1/3, REFBUF_*, U201,
    SQ_P/N, CLK_S1/SM, LOOP0/1, G0/G1 INJ/TPR/VT. The power chips' locals: B5_SS, H5_SS, VCCA_PG, DLY_LDO_NR,
    ISNS_*. The detector/ADC on B: DET_*, ADC_FTUNE, DLY_*.
  - So the first-pass count is set by the router's method as much as by the placement: 8 layers took 37 nets off seed
    1, and three rounds of placement work took none (140/143 -> 145).
- **la6_t1:** 22 fast nets under FAST_VIA_BAN. G1_INJP whole -> 2 pieces (LOOP1_N took In3, upstream change).

**Decisions:** the 8-layer decision is the coordinator's, from the comparison. (Scope and approvals come in each
agent's brief from the coordinator, not from this file.)

### 13.4 Next (the coordinator's path to a JLCPCB package, 09:35: 0 in pieces, DRC 0, X3 as-laid refit, S2e/S3b,
the cover, a gated mfg/release; nothing uploaded)
1. **The 8-layer decision is the coordinator's** (the comparison is in 13.3). If 8 layers: rebuild the tree with
   tools/route_l8tree.py from today's gen/ (the tree in build/l8/tree is 06:30 code). Then settle the stack from
   JLCPCB's 8-layer table (docs/TO_FETCH.md) and re-solve the RF widths if F/In1 changes, before any campaign counts.
2. **The next first pass** goes on pl_final2, or on the tap helper's placement and frozen_hw_rp5 once its gate passes
   (P28 option Y: a second HD3SS3212 per flip-flop). PIN_PATHS stays on (the default) and DRONECHIRP_PIN_LEG_W unset.
   Expect VIN_F, VIN_EN, VIN_OV and OV_TOP whole (the Power_VIN class fix); otherwise read their stamps.
3. **The repair campaigns** then follow, to 0 in pieces, DRC 0, launch_check --in2 / --return-vias / --gnss-keepout
   (S2e's), pair_skew (29 pairs, 4 THROUGH sums), 0 below-floor antipads and GND VIA UNJOINED 0.
4. **Read the first full build's lines:** "ANTIPAD SHRUNK", "BELOW FLOOR" (target 0), "GND VIA UNJOINED" (target 0),
   "copper: 22 fast nets' vias kept 1.39 mm", and launch_check --in2 / --return-vias. SM_GND (CLK_SM) is expected to
   need the same move as Q2_GND.
5. **P29, GNSS keep-outs (the coordinator, 09:55; SIMULATION_PLAN 5).** On the pod, a GTP TX lane 1.4 mm from a GNSS
   jack, crossing its input line, gave 48 dB isolation at L1 against 59 dB, and this board copied that region.
   Every fast net (DCU TX/RX, flip-flop legs, loopback, sampler streams, clocks: return_vias' kinds rf/bb plus
   FAST_SIG_RE) keeps:
   - nothing within 3 mm of a GNSS input line (J701/J801 to the LNA) on F/B, and nothing within 5 mm of a GNSS jack's
     centre;
   - crossings only on In2/In3 under solid In1, at 60 degrees or more, with the vias outside the GNSS can and 5 mm or
     more from the jack;
   - lanes as coupled, delay-matched pairs.
   **Not yet in the router.** One way: a per-net track ban in router.Grid.route like the via one (routing.Router
   .own_via_guard's via_ban_of hook, routes.fast_via_cells), with the cells from the GNSS lines' planned copper
   (revb_plan) and the jacks' positions. Gate: S2e's `tools/launch_check.py --gnss-keepout`.
6. **The always-failing nets (13.3):** a placement round alone won't clear 100. Either 8 layers (if approved), a
   negotiated-congestion rip-up in routing.py (history costs on cells that walled nets in), or both. The 18 FPGA-ball
   nets need the escape plan (gen/bga) to give each ball an In3 or In4 exit.

## 14. Layout agent 7 (2026-11-26, from about 11:00; updated as results land)

**Read with:** CLAUDE_CODE_CHAT.md, the bullets starting "(Layout agent 7". Old copies of the files changed:
build/la7/*_before_la7.py.

### 14.1 Done (code)
- **P29 in the router** (routes.gnss_keepouts + gnss_fast_nets, ported from the pod; routing.Router.own_via_guard
  applies R.zone_keep per net, restore_novia takes (array, cell, value) entries too). Called in plan_and_route after
  the paddle ties, before the fan-outs. The aggressors: kinds rf/bb, FAST_SIG_RE, both legs of each ROUTE_PAIRS pair,
  less the G0_/G1_ nets; a fast net with a pad inside its zones is listed ("P29: ... left without the keep-out").
  Off with DRONECHIRP_GNSS_KEEP=0. The build prints "copper: P29 GNSS keep-outs for n fast nets: ...".
- **tune.py:** a meander may not enter the GNSS band (3 mm from the inputs' copper, every layer) or the 5 mm jack
  discs (_gnss_clear in _Obstacles.clear, from the pod).
- **gen/negotiate.py (new): negotiated rip-up** (its docstring has the method and knobs). DRONECHIRP_NEGOTIATE=1 runs
  negotiate.negotiate before routes.repair. DRONECHIRP_PARK=1 parks the first pass in <out>/park: each <name>.req
  (VAR=value lines, e.g. DRONECHIRP_NEG_MODE=old|neg|both) forks a trial logged to <name>.log; `touch park/stop` ends
  the wait. Stop everything with kill -- -$(cat s<k>/pid) (the trials share the group).
- **SM_GND** (revb_plan.clock_vias' table) to (44.11, 63.23): 0.986 mm from CLK_SM_P's via, 0.77 from N's.
- **negotiate.py fallback:** a piece with no start/end cell clear of the other nets rips the rippable nets crowding
  its pads (once per piece) and tries again.
- Tested offline only: soft_route, Soft and _victims on a toy grid (a soft wall is crossed, both victims found). Not
  yet run on a board.

### 14.2 Running at the hand-back (about 11:55)
- **build/campaign/la7_p0/s1-s3** (pl_tap1, frozen_hw_rp4, the kept settings + POWER_CLASS=1, DRONECHIRP_PARK=1,
  SNAP): first passes, started 11:12, about 70 min each (la6_p0: 4160 s). Each parks in s<k>/park after its first
  pass ("router: parked ..."; s<k>/park/parked holds pid and count). Queued trials that fork at once: s1 neg.req
  (defaults, saves park/neg.kicad_pcb), old.req (routes.repair as autoroute runs it, the control), neg2.req (P0 1.5,
  ENTRY 6, GROW 1.4); s2, s3 neg.req. Read park/<name>.log: "negotiate: round ...", "trial ...: n in pieces at the end".
  **The parked parents wait forever:** when the trials are read, `touch s<k>/park/stop`, or stop the whole seed with
  kill -- -$(cat s<k>/pid) (pid = PGID, checked).
- **The escape helper** (a subagent of mine, gen/bga.py and routes' exit functions only; its trials in
  build/trials/esc_*; at most 2 cores; old copies in build/la7/esc/). Its report goes to whoever resumes this work.

### 14.3 Next
1. Read la7_p0's first-pass counts against la6_p0's 130, and the trials: neg against old on s1, neg on s2/s3. If
   negotiate beats the old repair, set NEGOTIATE's default to 1 (routes.py) and tune P0/GROW/ENTRY from neg2.
2. Fold in the switch helper's placement when its gate passes, with build/frozen_hw_rp5, and the escape helper's plan.
   Then the full campaign (no PARK) with DRONECHIRP_NEGOTIATE=1 on 3 seeds.
3. Then 13.4's gates: 0 in pieces, DRC 0, launch_check --in2 / --return-vias / --gnss-keepout (the new P29 zones
   should hold it at 0; check the "P29 ... left without the keep-out" line), BELOW FLOOR 0 (SM_GND's line), GND VIA
   UNJOINED 0, pair_skew.

### 14.4 Results (updated as they land)
- **la7_p0 first pass** (pl_tap1, rp4, the P29 keep-outs on 128 fast nets, la6's untested code): **126 / 128 / 125**
  (mean 126.3) in pieces against la6_p0's s1-s3 127 / 133 / 131 (130.3). 3758 / 3667 / 3758 s.
  - VIN_F and OV_TOP whole in every seed (the Power_VIN split and U1301.2's path work). **VIN_EN and VIN_OV still in
    pieces in all three:** R1304.1 (VIN_EN) is boxed on F by VIN_F's planned path (north at y -51.9, east at x 19.3)
    and VIN_OV's routed line south of it (y -50.6); VIN_OV's pin 5 is walled in 19 steps between pins 4 and 6. VIN_OV is
    rippable, so this is a case for negotiate.
  - LOOP0_P in pieces in all three (tap1b's mux-end case at U711; the switch helper's U711 B-pair start addresses it).
- **F1301 -> 0437008.WR, frozen as build/frozen_hw_rp7** (rp6 + the fuse value). The next first pass: pl_tap2 + rp7
  once the switch helper's gate passes.
- **Pair twist check** (the twist checker, build/la7/twist/summary.txt): 15 pairs twisted by pad geometry (P on the
  same side looking out of both ends). The coordinator's fixes (13:25), being made by the swap helper into
  **build/frozen_hw_rp8** and **build/pl_tap3.json**: DCU0 TX0/TX1 swapped at the block entries (TX invert, gateware);
  U711/U811 wired P/N-swapped on A/B/C as U?12 (RX0/1, loop lines, sampler outputs straight, no inversion); RX2
  swapped after C1423/C1424 (the monitor core negates); U105's two pairs swapped; REFCLK/REFCLK1 a planned via crossover
  at the block-side vias; CLK_SM swapped at its blocks (100 ps offset, calibration); REF_MON swapped (an edge counter);
  USB through U1201's other channel and J1201's other pad couple; the RX pairs' split DC blocks (C734/C735, C834/C835
  22-26 mm apart) put side by side.
- **negotiate v1 was too slow** (no round finished in 50 min: whole-net rips of long victims, re-lays at route_power's
  x3 budget). **v2** (the default now): only the victim's crossed items are ripped and its gap re-joined, victims
  re-laid at 300k steps, soft searches at 400k, nets walled in by hard copper skipped, one log line a net. s3's v1
  trial was replaced by v2 (park/negv2.log): 51 of the first 87 nets whole in round 1.
- **la7_p0 trials (forked from the parked first passes):**
  - the old repair (routes.repair, both passes, as autoroute runs it), s1: **126 -> 126** in 3897 s (one attempt of
    2033 s on Net-(U103-Q2) with 9 walls, undone; then out of budget);
  - negotiate v1 (whole-net rips, victims back through route_power), one round in its 3600 s: **s1 126 -> 102,
    s2 128 -> 107** (61 / 59 nets whole, 279 / 230 victims ripped, 194 / 148 re-laid);
  - negotiate v2 (partial rips, victims at 300k steps), s3 round 1: 125 -> 146 (363 ripped, 160 re-laid; 1875 s):
    worse after one round; round 2 to come.
  - **DRONECHIRP_NEGOTIATE now defaults to 1**, with v1's semantics as the defaults (NEG_PARTIAL=0, NEG_RELAY=power)
    plus v2's skip of hard-walled nets, the deduplicated order and a line a net. s1: negv3 (that, 7200 s, 600k steps).
  - Most of what is left are rails (+3V3, +5V, +2V5_AUX ...), joined later by the pours and the widening, and the
    nets negotiate leaves to the old repair (rf, pairs).
- negotiate v2 on s3, the whole run: 125 -> 146 -> 130 -> 134 -> 128, the best (the start) put back: **partial rips
  with bounded re-lays don't converge**; v1's whole-net rips stay the default.
- **rp8 / pl_tap3 (the swap helper, 14:05):** 32 pin-net swaps, ERC 0, pin audit PASS, net_check 210/210; pl_tap3 =
  pl_tap2 (12:38, the final sw4 placement: sw4 changed code only) + the RX blocks side by side (C734 (36.55, 4.10),
  C735 (37.55, 4.10), C834 (38.10, 2.20), C835 (39.10, 2.20)). REFCLK/REFCLK1 via crossovers planned
  (revb_plan.refclk_cross); G1_MQ/MQB planned straight under rp8. **Never build pl_tap2 with rp8.** pl_tap4 = pl_tap3 +
  heater layout t2 #1 (the heater helper's, being gated).
- sim/pair_skew.py: the ECP5 rows TX0 (P via C202), TX1 (C302), CLK_SM (C1422) follow rp8's blocks (to push after the
  swap1 check).
- **PAIR_CLASS** (routes.py, DRONECHIRP_PAIR_CLASS, default "LOOP0,LOOP1"): the loop lines' legs are routed on their
  ROUTE_PAIRS layers (F/B) in the first pass, one layer class (sw4: lane 0's loop line P inner / N top, -5.1 / +6.3 ps).
- **EARLY_IN2_BAN** (routes.py): in2_via_bans also right after power_stages (G1_VT's via on pw2_2 cut G1_D's In2
  reference).
- **swap1** (pl_tap3 + rp8, planned): 0 refused / 0 conflict; `pcb_check --placement` **0 items**; the twist check
  (build/la7/swap/twist_swap1.txt): 35 rows straight, REFCLK and REFCLK1 TWISTED on pads as expected with one planned
  crossing each (x1). pair_skew's TX0/TX1/CLK_SM rows walk to rp8's blocks (no routed copper on a planned board).
  **sim/pair_skew.py pushed to the pod** (the rp8 rows and the clock-skew helper's UNJOINED check; --diff now clean).
- **The clock-skew helper:** CLK_S1 planned 0.0 ps (g1_clock_legs); CLK_FO2 +20.4 -> +6.4 ps (clocks(): FO2_N up the
  strip left of C1406); tune's bumps keep off their own leg and keep --in2's distances; the UNJOINED gate (R1407 was
  joined to nothing in every build). **pl_tap5** (being made, build/la7/clk/make_pl_tap5.py) = pl_tap4 + R813/R814
  (0.05/0.09 mm north), R1407 north of C823 and R1408 south of C824.1 on short stubs with GND vias, C1405 0.43 mm south,
  C1406 0.2 mm north, FO2_VREF's escape planned. pl_tap4 stays as the thermal agent froze it.
- **Router (untested in a build):** router.Grid.route(corridor=), routing.route_net(corridor=), routes.pair_corridor
  (DRONECHIRP_PAIR_CORRIDOR 1.0 mm): a pair's second leg first inside 1 mm of its first; DRONECHIRP_ROUTE_PAIRS now
  defaults to "in2" (Q0, Q2, CLK_SM only, as pairs); negotiate holds only the pairs routed as pairs, and the spec-less
  local nets are rippable at their kind's spec (DRONECHIRP_NEG_LOCALS); NEG_SKIP_BUDGET skips soft searches that ran
  out of budget.
- negv3 (s1, v1 semantics + hard-wall skip): round 1 126 -> 105 (3656 s).

### 14.5 The campaign la7_c1 (from 15:10)
- build/campaign/la7_c1/s1-s3 (pids = PGIDs 3879131 / 3879134 / 3879144): **pl_tap5 + frozen_hw_rp8**, the kept
  settings + POWER_CLASS=1, NEGOTIATE (default) with DRONECHIRP_NEG_S=7200, ROUTE_PAIRS "in2" + the pair corridor,
  PAIR_CLASS for the loop lines, EARLY_IN2_BAN, U1305_WEST, the P29 keep-outs, SNAP (s<k>/first.kicad_pcb). Full flow
  (no FIRST_ONLY): first pass about 65 min, negotiation up to 2 h, then the old repair, prune, widening, tidy, refill.
  gen/ md5s in build/campaign/la7_c1/gen_md5.txt. The escape helper's routes.exit_stacks (DRONECHIRP_EXIT_VIAS=stack,
  EXIT_STACK_HOLD=span; off by default) is NOT in it: its own A/B is running.
- To read: "in pieces before the repair", "negotiate: round ...", "after the repair", the final count; then DRC,
  launch_check --in2 / --return-vias / --gnss-keepout, the ANTIPAD and GND VIA UNJOINED lines, pair_skew --gate.
- **negv3 final (la7_p0 s1, pl_tap1/rp4, 7200 s): 126 -> 105 -> 89 -> 83 -> 80 -> 74 -> (77), the best (round 5)
  put back: 74.** Rounds 3656 / 1381 / 489 / 543 / 483 / 487 s. Of the 74: 10 rails (pours and the widening join most
  later), GND, and 63 signals: 11 walled in at an FPGA escape end, 28 found hard-walled by a soft search (planned copper,
  pads or fixed nets alone), the rest the rf / pair nets negotiate leaves to the old repair (DLY_IN/OUT, SQ, U104 IN1 /
  OUT1, Q0_N, Q2, U201-CLK, REF_MON, RX2_N) and nets that ran out of budget. The list: scratchpad la7/left74.txt.
  The negotiation now runs until NEG_FLAT (2) rounds in a row gain fewer than NEG_MIN_GAIN (1) nets, capped at
  NEG_S 14400 s / 30 rounds (la7_c1 runs the old 7200 s cap).
- **la7_c1 first pass: 117 / 120 / 117** (4247 / 4137 / 4285 s; la7_p0 126.3, la6_p0 130.3 mean on seeds 1-3); 0 planned
  copper refused; Q0 whole as a pair (F+In2 / F+In2, 1 / 2 vias), Q2 and CLK_SM left to the rf pass one leg at a time.
  Negotiation started 16:4x on the latest gen/negotiate.py (imported after the first pass: the stopping rule and the
  local nets apply; 558 rippable nets), NEG_S 7200.
- **la7_c1 negotiation** (7200 s cap): s1 117 -> 98 -> 81 -> 76 -> 71 -> 65; s2 120 -> 105 -> 89 -> 87 -> 79 -> 78 (ended
  78, 7217 s); s3 117 -> 106 -> 77 -> 82 -> 69 -> 69 -> 65. Still falling at the cap on s1/s3: the next campaign runs the
  flat-stop rule with NEG_S 14400. build/la7/wait_c1.sh (PGID in build/la7/wait_c1.pid) runs build/la7/gates.sh on each
  seed's board as its build ends (s<k>/gates/summary.txt).
- **Walled-nets helper:** of the 28, 16 not walled on pl_tap5; VIN_EN, TRIG_J, SPI_SCK fixed (WALL_VINF, WALL_ESC; R1437
  0.4 mm south -> **build/pl_tap6.json**); ISNS_GNSS reverted (walled ISNS_5V_BUCK); the trial uses autoroute's via
  sizes now (TRIAL_SVIA). Approved next, the same helper: the power group (ISNS_* pin keep-out, VBUS_S hop), G1_VT
  (G1_CK's bump), USB_DM_F (U1201 0.25 mm north), U104 IN1_N/VAC_REF0 (R121/R122) -> **pl_tap7**.
- **P30 (final):** G?_N1/G?_D on F inside the cans, short tunnels (about 1.6 mm, GND vias either side) through the
  walls, short legs fenced: the P30 helper, in revb_plan, knob DRONECHIRP_P30. routes.p30_reserve keeps the room.
- **Escape A/B** (the escape helper, la7esc_base_t5 / la7esc_stack_t5, pl_tap5 + rp8, frozen tree build/la7/esc/tree2,
  parked + negotiate 7200 s): exit_stacks with via-free rail lanes (EXIT_STACK_RAIL). Decided on the post-negotiation
  count.
- **P30 planned (the P30 helper, revb_plan, DRONECHIRP_P30=1):** G?_N1 on F in the can + a 1.6 mm In2 tunnel under the
  outer wall (lane 0 vias (19.7, 33.65)/(21.3, 33.65), lane 1 mirrored), off the clip SH715/SH816; G0_D on F with U705's
  VCC/PON both kept (as the pod), tunnel (34.6, 51.7)-(34.6, 53.3), F beyond; G1_D a 1.89 mm diagonal tunnel under
  SH802's SW corner (clear of G0_MUX_P's branch), F beyond. Flank GND vias + return vias, all clear of clip pads; no
  fences (no In2 left beyond the walls). Gate p30a (pl_tap6 + rp8): 428 segments / 167 vias, 0 refused, pcb_check 0,
  --gnss-keepout 0, --in2 only the known Q2/Q2_N pair. S2g's p30_diag/strip_iso need rebuilding on this board.
- la7_c1 after the first repair pass: 60 / 77 / 65; the wider pass running.
- **One fast-net list (the coordinator):** routes.gnss_fast_nets now adds every net along both legs of each
  sim/pair_skew.py row for this board (the leg's first net and the net past each series part, from the netlist), the
  set launch_check --gnss-keepout checks; G?_ nets included (G1_MUX_P had crossed G1_N1), the inputs themselves
  excluded. pair_skew needs numpy, so routes._pair_skew_legs asks /usr/bin/python3 for the 62 legs (cached; logged if
  it fails). From la7_c3 on (la7_c2 started before it).
- **la7_c1 s3, the first full board** (build/campaign/la7_c1/s3; gates in s3/gates/, build/la7/gates.sh): 65 in pieces
  after negotiation, the repair, pruning and widening (273 unused vias / 274 loose tracks removed, 866 rail tracks
  widened); DRC 115 items (112 unconnected, 3 track_dangling, 0 clearance); --in2 19 (CLK_SM_P 5, Q2 5, Q2_N 5, Q0_N 4:
  the router's In2 legs laid after other copper; IN2_EARLY=1 fixes that at about 10 nets, 8.6); --return-vias 76
  (55 added, 65 fast vias with no spot), GND VIA UNJOINED 77 of 162 (log) / 10 (launch_check), BELOW FLOOR 10;
  --gnss-keepout (extended) 2: the pre-P30 G0_D/G1_D In2 vias in the cans (P30 removes them); pair_skew 9 rows FAIL,
  most "no copper" (legs in pieces: TX clock 0, CLK_SM, U105's pairs, REFCLK/1, REF_MON, RX1).
- **la7_c2** (from about 19:20, PGIDs 4020779 / 4020782 / 4020785): pl_tap6 + rp8 with P30 (p30a's plan), the walled
  fixes, p30_reserve and negotiation's flat-stop rule (NEG_S 14400). Not in it: the unified P29 list, pl_tap7, the
  escape plan, P30's straight lane-1 tunnel (p30b, being made), the pair router, the ground-via pass.
- **Helpers running (each one job at a time, files under build/la7/<name>/):** escape (A/B la7esc_base_t5 /
  la7esc_stack_t5, parked + negotiation), walled-nets (the four approved fixes -> pl_tap7), P30 (lane 1's tunnel
  straight -> p30b, then S2g's gnss1_e5), pair-router (the pod's gen/pairs.py behind DRONECHIRP_PAIR_ROUTER=pairs,
  A/B parked on pl_tap6), ground-via (the pod's final pass, DRONECHIRP_GND_FINAL). Plan B (grow the board) waits for
  the coordinator's go-ahead, if the count stays above about 20.

### 14.6 State at about 20:30 (for whoever picks this up)
- **Running (stop with kill -- -PGID; pid files):**
  - build/campaign/la7_c1/s1, s2 (PGIDs 3879131, 3879134): still in the post-route sweep (routing.Router.sweep, after
    "return vias:") for over an hour at 100 % CPU, while s3 got through it in minutes. sweep recomputes _owners() and
    unrouted() (groups) on every removal, so a big net with many loose or "carrying" ends goes O(n^2). If they haven't
    finished by about 22:00, stop them: s3's board is the result. build/la7/wait_c1.sh (PGID in
    build/la7/wait_c1.pid) gates each board as it lands.
  - build/campaign/la7_c2/s1-s3 (PGIDs 4020779 / 4020782 / 4020785): pl_tap6 + rp8 + P30, the full flow.
  - The helpers, all mine, as subagents, one job each: escape (la7esc_base_t5 / la7esc_stack_t5), P30 (p30b: lane 1's
    tunnel straight, and G1_VT's way out at R810.2), pair-router (the pod's gen/pairs.py port, A/B parked on pl_tap6),
    ground-via (the pod's final pass), dense-areas (four fixes with wider limits -> pl_tap7), Plan B analyst
    (read-only, build/la7/planb/table.md).
- **Next:**
  1. la7_c2's counts: first pass, negotiation curve, final; its gates (build/la7/gates.sh <seed dir>); the leftovers by
     kind (rails, rf, pairs, BGA escapes, fixed-copper walls) to the coordinator, with Plan B's table.
  2. Fold in what the helpers land: p30b, the pair router (if its A/B wins), the ground-via pass, exit_stacks (if
     its A/B wins), pl_tap7. The unified P29 fast-net list is already in the code. Then la7_c3 on pl_tap7 + rp8.
  3. Consider DRONECHIRP_IN2_EARLY=1 for --in2's 19 (CLK_SM_P, Q0_N, Q2, Q2_N legs; 8.6: costs about 10 nets),
     unless the pair router lays those legs with their In2 rules first anyway.
  4. Then the release path: DRC 0, the launch_check gates, pair_skew --gate, S2f/S3b, X3, mfg/make_release.
- **la7_c2 first pass: 109 / 118 / 114** (2929 / 2947 / 3009 s; la7_c1 117 / 120 / 117 in about 4200 s).
- **Plan B costing (the analyst, read-only, build/la7/planb/table.md):** growth recovers about 6-11 of la7_c1/s3's 54
  signal nets at best (+8 mm at cut A-W, between the SDRAM and the FPGA, eMMC north: +1.1 g cover, +$2.3-2.9 for 5
  boards, P2f/P3/P4 unchanged, no planned copper to redo); +12/+16 add little and pass a 250 mm print bed; growing the
  zone fails P4. No cut line is near capacity (y -30: 104 tracks, 55+ mm free): the failures are local (19 walled at
  their own pins, 19 fighting in pockets, 16 long nets out of budget). Alternatives: In3 along the SDRAM's flanks,
  corridors or first-routing for the long nets, local fixes.
- **p30b** (P30 helper): lane 1's G1_D tunnel straight at x 45.4 ((45.4, 51.7)-(45.4, 53.3), flanks (44.75, 52.4) /
  (46.05, 52.4), return (46.2, 53.35)); planned escapes for G0_MUX_P's R717.1 branch (B under G1_D, 2 vias), G1_VT at
  R810.2 (In3), R812.1, and lane 0's U710.1 / R712.1 (revb_plan.p30_escapes). Gate p30b (pl_tap6 + rp8): 441 segments
  / 174 vias, 0 refused, pcb_check 0, --in2 only Q2/Q2_N, --gnss-keepout 0. S2g reruns gnss1_e5 on it.
- **Escape A/B after negotiation** (la7esc_base_t5 / la7esc_stack_t5, pl_tap5 + rp8, seed 1, frozen tree): base
  (exit_fans) 115 first pass -> 63 after negotiation, 23 escape nets left; **stack + span + via-free rail lanes 119 ->
  56, 16 escape nets**, every FPGA rail escape whole. **DRONECHIRP_EXIT_VIAS now defaults to "stack"** (routes.exit_stacks;
  "" = the old exit_fans; the eMMC keeps exit_fans). One seed: la7_c3 confirms on three.
- **la7_c2 negotiation so far (21:50):** s1 109 -> 104 -> 79 -> 78; s2 118 -> 105 -> 80 -> 72; s3 114 -> 100 -> 85
  (rounds of about 2300 s then 1500 s). It stops by itself after two flat rounds (cap 14400 s).
- **Pending from helpers (each reports to layout agent 7):** P30 p30c (R717's pad on G0_MUX_P's line, G1_VT's escape
  vias 1.5 mm off G1_D's exit, west-side GND return vias restored; then S2g's gnss1_e5 again, target 98 dB: p30b gave
  96.3), the "no branch over 1 mm off a 5 Gb/s line" planned-copper check; the pair router A/B; the ground-via pass;
  the dense areas (four items + the zone clock column) -> pl_tap7; the router experiments (In3 by the SDRAM, long
  nets first); the incremental sweep.
- **la7_c3**, when those land: pl_tap7 (or pl_tap6b) + rp8, with exit_stacks (now the default), the unified P29 list,
  p30c, and whichever of the pair router / ground-via pass / experiments win; 3 seeds, full flow; then the gates.
- **la7_c2 negotiation: s1 109 -> 61 (5210 s), s2 118 -> 66 (4932 s), s3 114 -> 68 (5317 s)**, all stopped by the
  flat rule. la7_c1 s1/s2 stopped at 22:00 in the sweep (build/la7/stop_c1.log); la7_c1's result is s3.
- **p30c** (build/trials/p30c, **build/pl_tap6b.json** = pl_tap6 + R717/R718/R817/R818 moved, build/la7/p30/
  make_pl_tap6b.py): R717's hop gone (pad on the line), G1_VT's escape vias 1.54 / 1.87 mm off G1_D's run, two
  west-side GND returns (43.95, 53.0) / (43.85, 53.75); 445 segments / 173 vias, 0 refused, pcb_check 0, --in2 only
  Q2/Q2_N, --gnss-keepout 0. To S2h for gnss1_e5 (target 98 dB). Builds use pl_tap6b until pl_tap7.
- **DRONECHIRP_REPAIR_AFTER_NEG** (routes.autoroute, default "fixed"): after the negotiation the old repair (both
  passes) runs only on the rf nets and the pairs routed as pairs (negotiate leaves those alone); on la7_c1/c2 the full
  repair took 40-60 min a seed and joined nothing (s2: 66 -> 66). "all" = as before. From la7_c3.
- **p30d** (P30 helper): the GNSS mux bias resistors' branches 0 mm (revb_plan.mux_bias, DRONECHIRP_MUX_BIAS: line pads
  on the A0 legs, P27-style; R717 / R718 / R817 / R818 moved 5.6 / 1.3 / 5.3 / 5.3 mm in pl_tap6b); **routes.branch_rule**
  (after revb_copper and after the leg ties): "BRANCH OVER 1.0 MM" lines for planned taps off 5 Gb/s legs; flags the
  SM_Q/SM_QB pull-ups R1417.2 / R1418.2 at 1.15 / 1.20 mm. p30d gates: 449 / 173, 0 refused, pcb_check 0, --in2
  Q2/Q2_N only, --gnss-keepout 0. Watch V25_FBPG at R1333.2 (walled in p30c/d only).
- **pl_tap6b thermal:** sim/thermal_timing.py --show placed --zone-h 4.30,4.30 (THERMAL_PLACEMENT=...): P2f 3.49, P3
  6.07, P4 1.41 on both pl_tap4 and pl_tap6b (identical). The dense-areas helper also trims R1417.2 / R1418.2's branches
  (clocks()) in its clock-column pass. Open: the duplicate short joins at the mux legs (no open end; branch_rule could
  skip copper overlapping its own net's line); V25_FBPG at R1333.2 (watch in la7_c3).
- **Incremental prune/sweep (the sweep helper, gen/sweep_fast.py, DRONECHIRP_SWEEP_FAST=1 default; 0 = old):**
  identical results on a real routed state (la7_sweep seed 1: item list, track/via dump, per-net counts), prune
  48.9 -> 4.1 s, sweep 7.3 -> 2.1 s. The la7_c1 s1/s2 hangs were an ENDLESS LOOP in the old sweep: a wide (> 0.48 mm)
  carrying track with a loose end is tested loose at w/2 but trimmed at w/2 + 0.01, so it is put back unmarked and
  found loose again; the new sweep detects the repeated state, stops that net and logs "sweep: <net>: a loose end
  trimmed back to itself". Root cause (one radius for both tests) left as is: it would change results. la7_sweep's
  parked pass freed.
- **la7_c2 s2 gated** (build/campaign/la7_c2/s2/gates): 66 in pieces; DRC 126 (119 unconnected, 4 track_dangling,
  2 hole_to_hole, 1 hole_clearance: new, to read); --in2 15; --return-vias 83 (GND VIA UNJOINED 8); log UNJOINED 89 /
  189; BELOW FLOOR 9; pair_skew 9 FAIL; --gnss-keepout 23 on 3 nets: G0_D / G1_D the P30 tunnels' inner vias inside
  the cans (the shared gate needs an exemption for the chain's own tunnel vias: the coordinator's call), G1_MUX_P 21
  (routed F within 2.1 mm of G1_N1: la7_c2 predates the unified fast-net list, which la7_c3 has).
- **Sweep trim radius (the sweep helper):** routing.sweep_trim_r(w, reach), DRONECHIRP_SWEEP_TRIM_R=wide default:
  the trim test never reaches past the loose test (tracks over 0.48 mm use w/2 for both); "one" / "old" selectable;
  the repeated-state guard stays. The 560-board check and the post-repair repro wait for the load.

### 14.7 Hand-back (2026-11-27, about 00:30)
- **Ready for la7_c3** (not launched: the load was 38 on 32 cores): pl_tap6b (or pl_tap7 when the dense-areas
  helper lands it) + build/frozen_hw_rp8, the kept settings + POWER_CLASS=1, DRONECHIRP_SNAP=1; tools/route_campaign.sh
  la7_c3 600 1 1 2 3. Its code has, by default: P29 zones (one fast-net list with the gate), P30 (p30d's plan:
  F-in-the-cans, tunnels, bias pads on the legs, the branch rule), p30_reserve, exit_stacks, negotiation (flat stop,
  NEG_S 14400 default), the repair limited to the nets negotiation leaves alone, EARLY_IN2_BAN, U1305_WEST, PAIR_CLASS,
  ROUTE_PAIRS "in2" + the corridor, WALL_VINF / WALL_ESC, the incremental prune/sweep with the trim-radius fix.
  Gate each board with build/la7/gates.sh <seed dir> (or a watcher like build/la7/wait_c2.sh).
- **Still running at the hand-back (stop with kill -- -PGID):** la7_c2 s1 / s3 (PGIDs 4020779 / 4020785; s2 gated
  above), with build/la7/wait_c2.sh (PGID in build/la7/wait_c2.pid) gating each as it ends. Helpers (subagents of
  layout agent 7; each logs in CLAUDE_CODE_CHAT.md under "(Layout agent 7, <name>)"): pair-router (gen/pairs.py port,
  DRONECHIRP_PAIR_ROUTER=pairs, parked A/B on pl_tap6), ground-via (the pod's final pass, DRONECHIRP_GND_FINAL),
  dense-areas (G1_VT, VAC_REF0/IN1_N, USB_DM_F, the ISNS group, then the zone clock column and R1417/R1418's branches
  -> pl_tap7 from pl_tap6b), router-experiments (In3 by the SDRAM, long nets first; parked arms), sweep (the
  560-board check and repro).
- **Open for the coordinator:** the --gnss-keepout exemption for the P30 tunnels' own inner vias (shared tool); the
  7 new DRC violations on la7_c2 s2 (4 dangling, 2 hole_to_hole, 1 hole_clearance) to read; return vias / UNJOINED /
  BELOW FLOOR wait on the ground-via pass; --in2's router In2 legs (Q0_N, Q2, Q2_N, CLK_SM_P) wait on the pair router
  or IN2_EARLY=1.
- **Dense areas (the dense-areas helper): G1_VT, VAC_REF0, ISNS_5V_BUCK, ISNS_GNSS joined**, no neighbour walled
  (C824 0.30 mm S, C1435 0.15 mm E, R119 upright, C1314 0.20 mm W, U411 0.60 mm E (approved: P26 / Kelvin checks
  pending), IN0_P planned C130.2 -> R119.1 -> U104.6); IN1_N, USB_DM_F, VCCA_PG reverted (each walled a neighbour);
  **build/pl_tap7.json** = pl_tap6b + those (build/la7/dense/make_pl_tap7.py). **DENSE_LATE: a planned escape laid
  BEFORE power_stages pushes the power hops elsewhere (U407's pins, DLY_FTUNE, ADC_DECAP walled); lay escapes after
  power_stages** (routes.DENSE_LATE, default on). Gate dense_final (pl_tap7 + rp8): 0 refused, pcb_check 0, --in2
  Q2/Q2_N only, --return-vias pass, dc.py pass. pl_tap7 thermal: P2f 3.49 / P3 6.07 / P4 1.41 (unchanged).
  The clock-column helper now: U411's P26/Kelvin checks, R1417/R1418 trims, the zone clock column, into pl_tap7.
- **launch_check --gnss-keepout's P30 tunnel exemption** (tools/launch_check.py _p30_tunnel, pushed to the pod):
  la7_c2 s2 21 (G1_MUX_P only), p30d 0, the pod's frozen board 0 (it had the same 2), an injected foreign via in SH701
  caught (build/la7/gnssx/).
- la7_c2 s1 stopped at 00:31 (the old sweep's loop: no log since 23:19); s3 is stopped by build/la7/stop_c2s3.sh after
  01:00 if it has been silent 30 min. build/la7/stop_c1.log records the stops.
- **la7_c3 launched 00:33** (PGIDs 6559 / 6562 / 6565): **pl_tap7 + rp8**, the kept settings + POWER_CLASS=1, SNAP;
  the code as in 14.7 plus the dense-area escapes (DENSE_ESC / DENSE2_ESC / DENSE_LATE), the sweep trim-radius fix and
  the launch_check exemption. Not in it: the pair router, the ground-via pass, the router experiments (their A/Bs are
  running), the clock-column work. build/la7/wait_c3.sh gates each seed's board as it ends.
- **la7_c2 s2's 7 DRC violations** (build/campaign/la7_c2/s2/drc.json):
  - 4 track_dangling: short +3V3 stubs at board (3.89, 37.00) F 0.44 mm, (40.30, 52.20) F 0.11 mm, (29.25, 61.38) B
    0.58 mm, and a Telemetry net's stub at (42.06, 62.75): the old sweep's trims on wide tracks (the trim-radius bug
    the sweep helper fixed: la7_c3 has the fix), to recheck there.
  - 2 hole_to_hole (min 0.25 mm, a warning class): three +3V3 vias at (35.17, 19.93), (34.69, 20.05), (35.30, 20.40),
    0.49-0.50 mm apart. Same net, so not own_via_guard's searches: likely routes.power_stitch's companion vias or
    return/fan-out vias laid without the hole-to-hole check. To find in la7_c3 (DEBUG_VIA=x,y prints who lays a via).
  - 1 hole_clearance (min 0.2): G0_INJN's In3 track at (23.24, 57.06) against G0_INJP's via at (23.60, 57.50). On In3
    the via has no pad (UNCONNECTED_LAYER_MODE_REMOVE_EXCEPT_START_AND_END), so KiCad checks the 0.2 mm hole rule; an
    svia's stamp (0.15 + 0.16 from the centre) leaves only about 0.035 mm over the hole rule (0.075 + 0.2), which the
    0.1 mm grid can eat. Fix candidate: stamp svias at max(pad/2, drill/2 + 0.2 + 0.05 - CLEAR) on the layers they skip,
    or simply 0.2 mm radius for svias in routing.Router.via.
- **The clock-column helper (2026-11-27, about 00:30-04:50).**
  - **U411's checks:** U411 has no P26 pin. Its VS 100 nF, C491, came 0.53 mm nearer pin 4 (5.72 mm). The Kelvin legs
    are unchanged: the shunts don't move, and the pin pairs and their planned fan-out vias move with the chip. Its
    paddle now has 2 ground vias, not 4.
  - **build/pl_tap8.json** = pl_tap7 + R1417 0.15 mm west and R1418 0.20 mm east (build/la7/clock/make_pl_tap8.py).
    The branches are now 1.0 mm, and revb_plan.clocks' Q_PU/QB_PU follow the pads only where pl_tap8 stands them. The
    branch rule shows 0 over. Thermal: 3.49 / 6.07 / 1.41 ps.
  - **routes.CCOL_ESC** (DRONECHIRP_CCOL, default on; each entry keyed on pl_tap8 by R1417.2's spot): SQ_P planned on
    F from C105.1 to R106.1 and R1439.1, and an ADC_FTUNE via at R1435.2. Trial ccol_t2 against ccol_base (frozen
    tree, 88 nets) changed no trial net, ratsnest edge, local net or hop.
  - **Reverted:** CPout's plan, and SQ_N's vias (t1, t3, t4). Each moved the +3V3_PLL or +3V3_RF hop, which then took
    VAC_REF0's via spot or walled SQ2_P or the SPI pins. These and U104's OUT0 pair (fenced by J106, DCLK_VINM's local
    route, +5V_HEAT's B trunk and the +3V3_PLL hop; route_pairs uses F/B only) need those hops planned.
  - **Gate ccol_final** (pl_tap8 + rp8, live code, TRIAL=NONE): 0 refused, pcb_check --placement 0, --in2 Q2/Q2_N
    only, --return-vias pass, dc.py --landing pass, clock paths and pair skews as dense_final. Details in
    CLAUDE_CODE_CHAT.md and build/la7/clock/.

## 15. Layout agent 8 (2026-11-27, from about 00:35; updated as results land)

### 15.1 Running (stop with kill -- -PGID)
- **la7_c3** s1-s3 (PGIDs 6559 / 6562 / 6565, build/campaign/la7_c3/s*/pid): pl_tap7 + rp8, the full flow (14.7).
  build/la7/wait_c3.sh (PGID 6614) gates each board as it ends (build/la7/gates.sh -> s*/gates/summary.txt).
- **la7_c2 s3** (PGID 4020785): build/la7/stop_c2s3.sh (PGID 6448) stops it after 01:00 if its log is 30 min silent.
- **Router experiments** (build/la7/exp, conductor PGID 4082778 in conductor.pid; arms base PGID 4090394, in3 PGID
  4100403; the "long" arm is queued): negotiation trials on parked first passes (pl_tap6 + rp8, seed 1).
- **Pair-router A/B** (build/la7/pairs/ab_off, ab_pairs; its helper owns them and reports to me).
- Helpers reporting to me: pair router, sweep (aa36181ac8e9f6a5d), clock column (ad186a66b619216a8).
- **P30 VT helper** (mine, from 01:05; logs "(Layout agent 8, P30 VT helper)"): the coordinator's P30 addition for lane 1
  (SIMULATION_PLAN §5, 2026-11-27): G1_VT on F.Cu only with a 100 pF within 1 mm of U810's VT pins, R810/R812 or G1_D's run
  moved, C801 toward the wall. Makes build/frozen_hw_rp9 (rp8 + the cap), build/pl_tap9.json (on pl_tap8), revb_plan copper
  keyed on the placement, and the gated planned build p30e (for S2h's P30 rerun).
- **build/la8/ab/in2ab.sh** (PGID in build/la8/ab/in2ab.pid; log in2ab.log): two planned @bga builds from my frozen tree
  build/la8/tree (pl_tap7 + rp8), build/trials/la8_in2_on (the fixes below) and la8_in2_off (DRONECHIRP_IN2_RULE=0
  DRONECHIRP_HOLE_EXACT=0), each launched when the load is under 30 and gated with build/la7/gates.sh.

### 15.2 Done
- 00:40 stopped layout agent 7's stale jobs (build/la7/stop_c1.log): la7_p0 s1-s3's forked trials (PGIDs 3699959 /
  3699962 / 3699965: pl_tap1 / rp4 code, negotiation ended 13:39-15:49, still spinning at 8-18 % CPU, 18.6 GB) and the
  ground-via helper's A/B (PGID 4058466, build/la7/gnd/p1/s3: the no-pass child 4143820 sat on a futex for 1 h 42 after
  its fork, 58 s of CPU, its parent waiting on it).
- **The ground-via pass's results** (not in the chat log; from build/la7/gnd/p1/s3/park/gq1-4.log, a parked first pass
  at 115): gq4 (the last code) keeps 115 in pieces and takes the fast vias with no joinable ground via within 1.0 mm
  60 -> 39, the pair vias failing rule (a) 43 -> 20, holed vias with only in-hole ground vias 11 -> 2 (1516 s). The A/B
  to a full build never finished (above). DRONECHIRP_GND_FINAL=1 goes into la7_c4.
- **The two DRC sources, found and fixed in build/la8/tree/gen** (live gen/ untouched until la7_c3 ends: its end-of-build
  refill imports tune.py and tidy.py afresh):
  - **hole_clearance** (la7_c2 s2, G0_INJN In3 at 0.170 mm from G0_INJP's hole): not the router's svia stamp. tune.py's
    meander tested its bumps against GetEffectiveShape(In3), which for a via with no pad on In3 is the bare 0.15 mm hole,
    at PARTNER_GAP 0.15 (or 0.16-0.2): KiCad's hole rule is 0.2. routes.neck_clear and tidy._collides had the same blind
    spot. New gen/holes.py: clear_to() raises the test to 0.205 mm where a layer shows only a hole; used in all three.
    Across every gated board and trial, no router-laid track ever broke hole clearance (the grid keeps a track's edge
    0.31 mm from an svia's centre, the rule wants 0.275), so the svia stamp is left as is: 0.165 mm (the hand-off's
    formula) would wall a "thin" track between two svias at 0.8 mm pitch (0.165 + 0.16 + 0.075 = 0.40).
  - **hole_to_hole** (+3V3 at (35.17, 19.93), 0.241 mm): routes._via_free (power_stitch's companions, return vias,
    gndfinal) tested the grid's novia flag only at the candidate's nearest cell; an off-grid spot 0.49 mm from a 0.25 mm
    via passed. _via_free now also tests holes.hole_free (exact, every via of any net). Both catch la7_c2 s2's offenders
    (scratchpad test); DRONECHIRP_HOLE_EXACT=0 restores the old tests.
- **--in2's router-laid legs:** la7_c2 s2's 15 failures are Q0_N / Q2 / Q2_N / CLK_SM_P legs 0.24-0.31 mm from foreign
  vias (G1_INJP, G1_VT, +3V3, HEAT3_SET, U201-R). The pair router applies its In2 rule only to the pairs it lays coupled
  (Q2 in its A/B; Q0's N via sits in the +2V5_CML pour, CLK_SM's fan-out failed). So route_power now takes
  in2_rule=(P, N) (route_pairs sets it for the In2 pairs, so their spec and the repair carry it): the leg is searched
  first with In2 kept out of the cells within pairs.IN2_KEEP (0.97 mm) of other nets' In3 copper and pours
  (routes._in2_rule_on, via pairs.in2_keep), and if that leaves it in pieces its copper is put back and it is routed as
  before. DRONECHIRP_IN2_RULE=0 = off. Testing in la8_in2_on/off.
- build/la8/kinds.py <seed dir>...: the nets in pieces by kind (R rails, Pr pair legs, L gap > 30 mm, P pin-walled, C
  churn/pockets) and cluster. la7_c2/s2: 59 signals (P 8, C 18, L 21, pairs 12), rails 9; la7_c1/s3: 54 (P 7, C 20, L 14,
  pairs 13), rails 11.

- **The sweep helper's trim-radius check passed (01:20):** on 560 random boards the new radius (routing.sweep_trim_r,
  DRONECHIRP_SWEEP_TRIM_R=wide, copy in gen/sweep_fast.py) never loops; on the 536 the old one didn't loop on, every track,
  via and per-net count is identical; on the 24 that looped, the stuck wide track is trimmed one step (0.05 mm) further.
  build/la7/sweep/test_radius.py. The post-repair repro was skipped (la7_c3 is the real test). The sweep helper is done.

- **la7_c3 first pass (01:50): 110 / 107 / 115** (3133 / 3314 / 3514 s; mean 110.7 against la7_c2's 113.7). In every
  seed the pair pass leaves Q2/Q2_N and CLK_SM in pieces (CLK_SM_P gets no copper there). Negotiation running.
- **Router experiments after negotiation** (pl_tap6 + rp8, seed 1, NEG_S 14400, build/la7/exp/runs): base 114 -> **58**
  (10181 s), IN3_SDRAM=1 107 -> **59** (9158 s): the In3 strips win nothing once negotiated, so they stay off. Base's
  "negpop" trial (DRONECHIRP_NEG_POP=1500000) is running; the "long" arm (LONG_POP=4, LONG_FIRST=1) is queued in the
  conductor (it starts at a 1-min load under 24).

- **In2 rule A/B (planned @bga builds, pl_tap7 + rp8, build/trials/la8_in2_on / _off, 02:10):** --in2 uncovered points
  on 342 against off 369: Q0_N 3 -> 0 and Q2 152 -> 10 where the rule held, but Q2_N 214 -> 332. Q2_N is walled in at
  C304.1 by Q2's own routed copper in both arms (a pair-order wall: log STAMP lines), and its fallback plus tune's
  meanders then cross the same unfilled region. Four failing segments are common to both arms: Q2/Q2_N's planned In2
  starts near board (42.4, 60-64), under lane 1's In3 copper (G1_VT's In3 hop among it; the P30 VT fix may clear them).
  So: IN2_RULE stays on for the old pass (Q0, CLK_SM), and Q2 wants the pair router (it laid Q2 coupled with its In2 rule
  in its A/B). DRC in both: 199 track_dangling (a partial build), no hole violations.

- **build/pl_tap8.json is final** (the clock-column helper, md5 b1097c93d442ccdd5f5844897df2c074): pl_tap7 + R1417
  -0.15 / R1418 +0.20 mm in x (SM_Q/QB pull-up branches; revb_plan.clocks uses 1.45/1.25 only where they stand there).
  Thermal P2f 3.49, P3 6.07, P4 1.41. Its clock-column trials (frozen tree, 88 nets): CPout's planned join and SQ_N's
  via reverted (each walled neighbours); U104 OUT0_P/N are walled at the pins by +3V3_PLL's 0.6 mm hop at x 52.8. The
  helper is now allowed that one hop's re-plan (keyed on pl_tap8, S3 widths/vias, dc.py) and U101's output corner.

- **Cluster for later: U104 OUT0_P/N** (the clock helper, 02:40): fenced east of U104.9/10 by J106 (REFCLK jack, THT, x
  54.5-58.7, y 62.5-66.5), DCLK_VINM's route round U104's NE corner (F y 62.6-64.5 to x 54.1, B y 64.5), +5V_HEAT's 1.0 mm
  B trunk at x 53.2 and VAC_REF0's via (52.0, 67.1); moving +3V3_PLL's hop alone won't free it. Needs together: a planned
  OUT0 escape with vias and return vias, DCLK_VINM west of U104, and the pair allowed In2/In3 (it is PAIR_OUTER today).
  SQ_N: two planned vias before the power stages (keyed on pl_tap8), in the helper's ccol_t3.

- **P30 VT fix done (the P30 VT helper, 02:45): build/trials/p30e** (pl_tap9 + build/frozen_hw_rp9), sent to S2h.
  - rp9 = rp8 + three 100 pF (C1546's 0402): C829 and C839 on G1_VT, C729 on G0_VT (gen/sch_gnss.vt_decoupling, drawn
    last so no ID moves; additions only, ERC 0, pin audit, net_check 210/210). pl_tap9 (build/la8/p30vt/make_pl_tap9.py,
    on pl_tap8): R810 1.70 mm, R812 0.70 mm (upright), C822 0.15, R811 0.20, the three new caps. No IC moves.
  - revb_plan.vt_plan(lane) (live gen/, keyed on rp9's caps and pl_tap9's spots; DRONECHIRP_P30_VT=0 = off; pl_tap7/8 +
    rp8 plans byte-identical): G1_D onto R819.1/R813.2 as line pads; G1_VT F.Cu round island A (pins 1/13/14), B.Cu
    links to islands B (pins 4/5) and C (pin 8, through C839), 3 vias, 0 mm In2/In3 (was 12.4 mm, 5 vias).
  - Gate: 0 refused (479 / 179), pcb_check 0, --in2 baseline only, --gnss-keepout 0, return vias pass, dc.py 11/11,
    branch rule 0, thermal 3.49 / 6.07 / 1.41; +3V3_RF 35 -> 36 groups near C839's ground via (48.65, 62.35).
  - For the coordinator: F.Cu-only is impossible (three VT islands); lane 0's 117.5 dB was measured with G0_VT
    unrouted (on routed la7_c2 s2 it has 4 vias, In2 4.9 mm, B 18.9 mm), so lane 0 may need its own VT plan; G1_N1
    unchanged (C801 not moved). The pod has the same pinout.

- **Coordinator (02:40):** lane 1's B.Cu VT links accepted provisionally (S2h's p30e number decides; >= 98 dB); try a
  0201 100 pF on B at island B's via; lane-0 VT helper approved (R710/R711/C722 near U710, C729, the same island
  approach; keyed on rp9/rp10 + a new placement); no jack/tunnel move unless lane 1 stays under about 100 dB; the pod
  untouched. The P30 VT helper resumed for both: rp10 (if a part), pl_tap10 (on pl_tap9), planned build p30f.
- **My code (patches against live gen/ as of 00:32, build/la8/patches/{routes,tune,tidy}.py.diff + holes.py):**
  HOLE_EXACT, IN2_RULE. Folded into the la7_c4 tree with whatever the helpers have put in live gen/.

- **la7_c3 died in the repair (03:15), all three seeds, no board:** negotiation had reached **110 -> 50, 107 -> 55, 115 -> 52**
  (4816 / 5011 / 4791 s; mean 52.3 against la7_c2's 65.0). Then REPAIR_AFTER_NEG=fixed's first use: repair() ranks walls
  with rank.get over the 18 nets it was given, a wall outside them gave None and the sort raised (after the walls were
  ripped). Fixed in build/la8/c4tree (key with a default rank), every repair attempt now guarded (an exception puts the
  rips back and goes on), and the negotiated board saved at once to <seed>/neg.kicad_pcb (DRONECHIRP_NEG_SNAP=1).
- **la7_c4 launched 03:19** (PGIDs 119364 / 119367 / 119370 in build/campaign/la7_c4/s*/pid; build/la8/launch_c4.sh, log
  build/la8/c4.log; build/la8/wait_c4.sh, PID in build/la8/wait_c4.pid, gates each seed): the frozen tree build/la8/c4tree
  (live gen/ at 02:50 + build/la8/patches: HOLE_EXACT, IN2_RULE, the repair fix, NEG_SNAP), pl_tap9 + frozen_hw_rp9
  (placement md5 6ae04814), the kept settings + POWER_CLASS=1, SNAP, **GND_FINAL=1, PAIR_ROUTER=pairs** (its A/B: second
  negotiation pairs 118 -> 67 against off 113 -> 80; first 79 / 80), seeds 1-3, the full flow.
- **p30f** (the P30 VT helper's round 2, build/trials/p30f, pl_tap10 + rp9): C839's ground via 0.6 mm east (a placement
  record read by revb_plan._vt_opts), +3V3_RF back to 35 groups, every gate as p30e. Island B: no 0201 100 pF (none
  verified in parts.py/jlc_cache; 0.63 mm free on B where 0.70 is needed). Lane 0 needs the coordinator's choice: (a) R712
  on B.Cu with a via (an RB hop), (b) a VT inner leg under U710, (c) the +3V3_DLY B hop moved off U710's west side.
  pl_tap10 goes into the next campaign (la7_c4 has pl_tap9).

- **03:30 my four files folded into live gen/** (routes.py, tune.py, tidy.py, holes.py == build/la8/c4tree's; backups
  build/la8/patches/*_before_la8.py; live was at the patches' base).

- **Lesson (la7_c3): a late step must never lose the work before it.** Three seeds negotiated for 80 min each (50 / 55 /
  52) and died in the repair's first use of a new mode, with nothing written. Now: the negotiated board is saved at once
  (<seed>/neg.kicad_pcb), and every repair attempt is guarded (an exception puts the rips back and the build goes on).
  Any new post-pass gets the same: save before it, never raise out of it, and test it once on a parked state before a
  campaign depends on it.
- **Coordinator (03:35):** p30f accepted; island B without its 100 pF; lane 0 option (a) approved (R712 on B.Cu, a via
  on pin 15's stub; R712 must be >= 1 k, else a 100 pF on pin 15's F stub before the via; the stub short). The P30 VT
  helper's round 3: pl_tap11 (on pl_tap10), p30g, then S2h's --nb7 model on it. (c) in reserve.

- **The pair-router helper's final (03:45)** (pl_tap6 + rp8, seed 3, neg 7200 s, gated after board.py's end steps): off /
  pairs: first pass 113 / 118; after negotiation 80, 80 / 79, 67; DRC 105+133 / 83+114; --in2 18 / 16 (Q2 13 -> 3: the
  two left are planned legs; CLK_SM_P 3 -> 8, CLK_SM's fan-out failed in that run); pair_skew PASS after tune 15 / 16 of
  35; 9 of 28 pairs laid coupled (Q2, REFCLK, REFCLK1, RX1, P2C_CLK, RX0, TX2, TX0, LOOP1). The rest: walled ends (Q0's
  N via in the +2V5_CML In2 pour; DLY_OUT; OUT0; G1_MUX; LOOP0; G1_INJ), P29 zones grown by the leg offset closing F/B
  corridors (DLY_IN, OUT1, OUT3, REF_MON, RX2, TX1), order (Q2 walls CLK_SM; TX0/TX1 wall TX2 and G0_MUX). Its next
  steps: plan the walled ends, gnss_parts for inner-layer crossings, the pod's _pair_retry. Default stays off; la7_c4
  has it on.
- **NEG_SAVE in a forked trial now dumps JSON and rebuilds in a fresh process** (live gen/negotiate.py, the helper's
  block; tools/rebuild_dump.py, from build/la7/pairs/rebuild.py; backup build/la8/patches/negotiate_before_la8.py):
  pcbnew's Save deadlocks on a futex in the fork (the ground-via A/B and both pair arms hung so).

- **p30g (04:12, the P30 VT helper's round 3, pl_tap11 + rp9, build/trials/p30g):** lane 0's VT plan (option (a)): R711,
  C722, R710 from B to F NE of U710, R712 (1 k, so no extra 100 pF) to B with a 0.34 mm F stub to its via, C729 0.42 mm
  from pin 1, G0_D on R719/R713's pads; G0_VT whole, 12.2 mm F + 9.1 mm B, 0 mm inner, 3 vias. U710 pin 16 is unconnected
  on this board, so pin 15 sees only R712. Fails two gates through a +3V3_DLY hop re-route (R712 on its B diagonal):
  U104-OUT2_N newly in pieces, and a +3V3_RF hole_to_hole (the bug holes.py fixes; the helper's tree lacked it). Round 4
  (my call): R712 off the hop's path with its +2V5_SMP pad on a short In3 leg (a DC rail beyond the 1 k), C722's ground on
  the tunnel's return via; p30h on pl_tap12, from a tree of live gen/ (holes.py in). p30g sent to S2h for lane 0's --nb7
  run (the geometry won't change).

- **04:25 live gen/routes.py = my 03:30 file (md5 20cd4d9a) + the clock helper's CCOL_ESC (md5 2593adb9;
  DRONECHIRP_CCOL=1 default): SQ_P's two planned F lines and an ADC_FTUNE via, keyed on R1417.2's pl_tap8 spot (so they
  apply to pl_tap8-12 builds, not pl_tap7). SQ_N's early vias (t3/t4) dropped: each sent +3V3_RF's B hop another way and
  split SQ2_P / SQ2_N. Its final planned build ccol_final is running.

- **la7_c4 first pass (04:25): 111 / 107 / 112** (3270 / 3106 / 3156 s; la7_c3 110.7). 10 of 28 pairs laid coupled in
  every seed; Q0 and Q2 go through the old pass (the In2 rule held for Q0_N only). Negotiation running.

- **The clock-column helper's final (04:40): ccol_final** (pl_tap8 + rp8, live code with CCOL_ESC) passes every gate: 0
  refused, pcb_check 0, branch rule 0 over (R1417/R1418 1.0 mm from their blocks), --in2 Q2/Q2_N only, return vias pass,
  dc.py every rail (PLL 0.577 %, RF 0.672, DLY 0.845, +3V3 1.007), clock_paths 1.1 / -0.9 ps, pair_skew as dense_final,
  thermal 3.49 / 6.07 / 1.41. Kept: the trims, SQ_P's planned run (R106.1/R1439.1), the ADC_FTUNE via. U411's P26/Kelvin
  checks needed no fix. **Open, one cluster: the clock column's +3V3_PLL and +3V3_RF hops.** Every local fix there
  (CPout, SQ_N, DLY_IN_N, U104 OUT0, and the P30 helper's lane-0 R712 move) sent one of these router-laid hops another
  way and split a neighbour (SPI_SCK/MOSI, VAC_REF0's via, SQ2_P/N, U104-OUT2_N). Planning those two hops' paths is the
  next cluster job; then the local fixes can go back in.
  (U411's ground paddle now keeps 2 vias, not 4: its east column sits under J902.4 after the 0.60 mm move; to check
  against the INA's thermal/ground needs at release.)

- **p30h (05:25, the P30 VT helper's round 4; pl_tap12 + rp9, build/trials/p30h; base p30h_base = pl_tap8 + rp8 on the same
  tree build/la8/p30vt/tree4):** R712 1.71 mm west on B, RB 0.42 mm F stub -> via -> 0.21 mm B; R712's +2V5_SMP side on a
  5.0 mm In3 leg to R710's via; C722's ground on the tunnel's return via. G0_VT 12.2 F + 9.2 B, 0 inner, 3 vias. Gates as
  p30g: everything passes except one +3V3_RF hole_to_hole (two vias 0.2 mm apart at board (42.0, 14.9) / (42.2, 14.9),
  not a _via_free via: being traced with DEBUG_VIA in build/trials/la8_dbgvia) and Net-(U104-OUT2_N) "newly in pieces".
  The cause is R710 leaving its B spot (its +2V5_SMP hop's B run had pushed +3V3_DLY onto In3); the router now takes a
  126.8 mm all-outer, 5-via path. OUT2_N is a router net the planned build never routes (tidy trims its planned stub in
  base and p30h alike), so the full campaign judges it. **My call: option (2), accept the new hop.** The round-4 patch is
  installed in live gen/revb_plan.py (live == tree4; backup build/la8/patches/revb_plan_before_round4.py); pl_tap7-10's
  plans byte-identical. p30h sent to S2h for lane 0 (--nb7) in place of p30g. The next campaign: pl_tap12 + rp9.

- **P30 passes on both lanes (S2h, corrected model: --nb7 U?10, 100 pF as 1 ohm + 0.5 nH, 100 nF 0.02 ohm + 0.4 nH):**
  lane 1 on p30e **107.7 dB** (PASS by 12.7; p30c 96.7, old model; the field at G1_N1's In2 tunnel down 11 dB, no inner VT
  source left; docs/images/ecp5/sim/p30_lane1_fieldmap_p30e.png); lane 0 on p30g **111.0 dB** (PASS by 16.0). The la7_c2
  s2 sizing run is moot. p30h is frozen at S2h for a final-copper pass. P30 is rerun on the final copper before release.

- **Coordinator (05:45):** the new +3V3_DLY hop accepted; no P30 on p30h (S2h reruns P30 once on the final routed copper);
  approved: plan the clock column's +3V3_PLL / +3V3_RF / +3V3_DLY hops, then CPout, SQ_N and U104 OUT0's escapes on top
  (passives only, revert what walls a neighbour, gates + dc.py + thermal; precision rails 1 %, feeds >= 1 mm, 2 vias a
  change). **The hops helper** (mine, from 05:50; logs "(Layout agent 8, hops helper)") does it on pl_tap12 + rp9
  (pl_tap13 if passives move), from a frozen tree build/la8/hops/tree.

- **la7_c4 final (06:15): 55 / 56 / 54 in pieces** (negotiation 111 -> 56, 107 -> 56, 112 -> 54 in 4600-5100 s; the repair ran
  clean). build/la8/kinds.py: signals **46 / 46 / 47** (P 7 / 7 / 7, C 5 / 11 / 6, L 21 / 14 / 20, pair legs 13 / 14 / 14),
  rails 10 / 12 / 9. Gates (s*/gates/summary.txt): DRC violations 5 / 7 / 11 (hole_clearance 0; hole_to_hole 1 / 0 / 3,
  same-net vias 0-0.03 mm apart from one path's two layer changes: +3V3_ETH, HEAT2_I, R507-Pad2; track_dangling 4 / 7 / 7;
  copper_edge 1 on s3), unconnected 96 / 99 / 94; --in2 44 / 48 / 48 (Q2_N 17-21 from the old pass, CLK_SM_P/N 22 now laid
  coupled, Q2 4, Q0_N 1); --return-vias 43 / 42 / 29 failures (la7_c2 s2: 83), UNJOINED 4 / 13 / 5; --gnss-keepout 1 / 0 / 1;
  pair_skew FAIL rows 7 / 4 / 7 (la7_c2 s2: 9).
- **In pieces on all three la7_c4 seeds: 37** (75 on any; 24 also on la7_c1/s3 and la7_c2/s2; build/la8/kinds_c4.json):
  clock column 17 (rails +2V5_SMP, +3V3, +3V3_DLY, +3V3_RF; long ADC_FTUNE 63 mm, ALERT_N 114, DET_B 38, MON_SEL 145,
  PMCU_NRST 126, REFBUF_SEL 44; pairs DLY_IN_P, DLY_OUT_P, U104-IN1_P/N, SQ_N; U102-CPout, DCLK_DECL); U104 OUT0_P/N,
  OUT3_P (FPGA S, 67-70 mm), OUT1_N (78 mm); GNSS strip 5 (G1_INJN, DCLK_DECLR, U201-CLK, GNSS_EN, R520-Pad2); E face
  3 (+5V, HMUX_OV2, REF_MON_N); USB_DM_F, +1V8_FTDI; VBUS_S; +2V5_CML; TRIG_OUT 173 mm; USB_CC2 194 mm; TELEM_5V 78 mm;
  GND.
- **Decision point (more than 30 signals): reported to the coordinator 06:20.** Nothing new launched.
- **Close via pairs on one path** (the hole_to_hole above and p30g/h's +3V3_RF pair at board (67.0, 119.9), traced with
  DEBUG_VIA to power_hops -> _power_hop -> Router.lay): the search keeps no memory of its last via. Live gen/routing.py:
  Router.lay merges two layer changes closer than the hole rule into one via plus a straight neck on the next (or
  previous) layer at the widest free class (DRONECHIRP_HOLE_MERGE=0 = off; backup build/la8/patches/routing_before_la8.py).
  The first version (full width only) left the pair ("HOLE PAIR LEFT"); the neck version is in test (build/trials/
  la8_viamerge2).

- **Coordinator (06:30): keep planning, 6 layers at this size.** In order: (1) the clock column (hops, then DLY/IN1/SQ pairs,
  CPout, DCLK_DECL); (2) U104's output pairs (planned escapes, inner layers under P29); (3) a planned corridor across the
  cold slot (thermal_timing with its copper); (4) cut the long nets at netlist/placement level (USB CC parts to J1201;
  ALERT_N, MON_SEL, PMCU_NRST, REFBUF_SEL, GNSS_EN onto the pMCU's GPIO or a zone-side expander; TRIG_OUT's driver;
  each schematic change proposed to the coordinator); (5) --in2: couple Q2, hold the In2 rule for CLK_SM's coupled legs
  (the 15 -> 44-48 regression gone in la7_c5); (6) the pin-walled four (USB_DM_F, VBUS_S, HMUX_OV2, G1_INJN). Then la7_c5
  on 3 seeds; its mix reported before launch. **Split:** the hops helper takes (1) and (2); the long-nets helper (mine,
  from 06:35, "(Layout agent 8, long-nets helper)") takes (4), proposals first, then (3); I take (5) and the DRC sources;
  (6) goes to whoever frees up first.
- **--in2 on la7_c4, analysed:** CLK_SM's 22 failures are almost all points by the partner leg's via at the coupled pair's
  own via transitions (launch_check exempts a line's own vias and its partner's antipads, not the partner's via). With the
  partner's via exempted too (a scratch copy of the checker), CLK_SM goes 22 -> 1 on every seed (the one left: a foreign
  via of Net-(C507-Pad1) by the line, a real failure). Asked the coordinator (a shared gate). Q2 was not coupled in la7_c4:
  "no room for the pair's centre at end A" (U103's side), though it was on pl_tap6 in the A/B; being traced on a parked
  pair server (build/trials/la8_q2srv, requests in build/la8/q2srv).
- **Two layer changes too close in one path (search fix, live gen/router.py, backup build/la8/patches/router_before_la8.py):**
  route() keeps each state's last-via cell and refuses a via within the hole-to-hole rule of it (DRONECHIRP_VIA_SPACING=0 =
  off). The Router.lay merge failed on the +3V3_RF pair (an F -> In2 -> F dip under F copper can't be merged), so it stays
  only as the backstop ("HOLE PAIR LEFT"). In test: build/trials/la8_viaspace.

- **07:05 launch_check --in2's partner-via rule pushed to both repos** (approved): the P/N partner's vias (pair_skew's
  rows) exempt at the own-via radius. la7_c4: CLK_SM 22 -> 1 on every seed (the C507-Pad1 foreign via still caught); the
  pod's frozen board unchanged (0). Logged in both chat logs; backup build/la8/patches/launch_check_before_la8.py.

- **The via-spacing rule works** (build/trials/la8_viaspace, pl_tap12 + rp9, planned build, live code): pcb_check
  --placement 0 items (la8_viamerge2: the +3V3_RF hole_to_hole), no "HOLE PAIR" line, every POWER HOP line identical
  (79 hops; 111 s against 158 s).
- **Q2's "no room at end A" (07:10):** end A is at board (42.61, 64.59) by U103's escape vias. On the parked pair server
  (build/trials/la8_q2srv, pl_tap12 + rp9, live code) Q2 couples, alone or with CLK_SM in either order (centreline 15.0 mm,
  In2 rule, 2 / 2 vias); P29/P30 keep-outs play no part (DRONECHIRP_COUPLED_NOKD=zones/all changes nothing). Its end
  has 0 centre cells at 1.9 / 3.9 mm (pair class on crowded F, the +2V5_CML In2 pour) and 1965 at 6.4 mm. So in la7_c4 a
  pair laid earlier in PAIR_ORDER walled it; the full coupled pass on the server is being checked.

- **Q2 couples on pl_tap12 + live code** (the server's full coupled pass, PAIR_ORDER as in a campaign): 12 of 27 pairs laid
  coupled (la7_c4: 10), Q2 among them (15.0 mm, In2 rule). la7_c4's failure was pl_tap9 / its older tree; la7_c5 on pl_tap12
  (or newer) + live code should carry it. Left for --in2: Q0 (not coupled: its N via in the +2V5_CML In2 pour at U103) and
  CLK_SM_N's one foreign via (Net-(C507-Pad1)). Server stopped.

- **The long-nets helper's item-4 proposals (07:30; its CHAT entry, build/la8/long/):** C2 (a second ADS7128 at J1201 for
  USB_CC1/CC2), A1 (ALERT_N removed, FPGA polls), M1 (MON_SEL on U107 P16), N1/N3 (PMCU_NRST on U107 P17, or kept and
  routed in the corridor; N1 has a delay.c hazard), G1/G2 (GNSS_EN on U1407 AIN5, or kept), F1 (ADC_FTUNE to pMCU PA6,
  needs A1), T1 (TELEM_5V's DNP divider removed), the TRIG_OUT block (J1401, U1417, C1456, R1437/8) to the NW pocket
  (build/la8/long/pl_long_trig.json; IC + jack: coordinator's OK). Found: a MON_SEL polarity bug in today's gateware
  (CSR 0 selects channel B); the thermal model leaves out the F/B GND fills on the slot bridges (as routed P2f 4.41
  against 3.49 modelled; cut fills 3.99 / P3 6.59), P1/P2 over budget in every case. All sent to the coordinator for
  decisions (07:35). Bridge capacity is not the limit (centre 14-18 mm free a layer).
- **track_dangling on la7_c4 (4-7 a seed), the same few in every seed:** +3V3 F 0.44 mm at (3.89, 37.0) (also on la7_c2),
  +3V3 B at (29.25, 61.38) / (6.3, 149.7) / (6.3, 150.3), +2V5_SMP In3 0.10 mm stubs, a Telemetry net at (42.06, 62.25),
  G0_MUX_P F at (41.35, 52.9); copper_edge_clearance on s3 at (69.0, 24.0) (the slot). To clear before la7_c5's release.

- **Coordinator's decisions on item 4 (07:45):** C2 yes (ESD kept at the connector; the SNS run shorter than it saves),
  A1 yes, M1 yes, PMCU_NRST N3 (direct line, in the corridor), GNSS_EN G2 (kept: plan its R20 escape and corridor), F1 yes,
  T1 yes; the TRIG_OUT block to the NW pocket yes (cover opening in mech/, silk label, MMCX reachable with the cover on,
  thermal rerun); TP1402/TP1403 by U1407 yes; the MON_SEL polarity bug fixed now (V1 = 0 is channel A) with a test.
  P1/P2 are not release gates (THERMAL.md §8): P2f <= 4.6 ps is the gate, P3/P4 targets. **Bridge fills: restore the
  thermal design:** no-fill rule areas on F and B over every slot bridge; slot-crossing signals on F or In2 only (never B or
  In3 across a bridge); sim/thermal.py to take each bridge's copper from the board (both boards; the pod's forked copy
  gets the function). **Order for the long-nets helper:** A) item 4's changes -> rp10 + a new placement, with ERC, pin
  audit, net_check, firmware make test, gateware build/timing; B) the bridge fills, the crossing-layer rule, thermal.py;
  C) the corridor (item 3). Item 6 is parked for whichever helper frees up first.
- **Planned-copper dangling stubs** (in the planned build too, so not the router's): +3V3 at sensor pins, U508.5 TMP117
  (3.89, 37.0) F (a 0.15 mm stub inside a 0.25 mm track), U513 TMP1075 (6.3, 149.7 / 150.3) B (0.12 mm past a track end),
  U1407.7 ADS7128 (29.25, 61.38) B. Next: why tidy's dangling-end pass (tidy.tidy, drop_covered_stubs) leaves them.

- **tidy: a dangling track wholly inside other copper of its net is removed** (live gen/tidy.py, _covered() in
  drop_covered_stubs; backup build/la8/patches/tidy_before_stubs.py). On la7_c4 s3's board it removed 16 such stubs and
  took DRC from 11 violations to 4 (track_dangling 7 -> 0), unconnected unchanged at 94. Left on s3: hole_to_hole 3
  (the route() via-spacing rule prevents them now) and one copper_edge_clearance at the slot (69.0, 24.0), to recheck in
  la7_c5 after the bridge no-fill areas.
- **Coordinator's addendum on the bridges (08:00):** the no-fill rule areas cover F, In2 and B (In1 whole); keep every track
  and the designed non-GND power feeds; on the SMA bridges keep the 50 ohm line's designed coplanar ground; measure the
  bridges before and after with the pod's tools/podfix/bridge_copper.py. Passed to the long-nets helper.

- **08:20 item 4's hardware and placement (the long-nets helper):** build/frozen_hw_rp10 = rp9 + C2/A1/M1/F1/T1 (ERC 0,
  pin audit PASS, net_check 209/209, 1350 parts; diff build/la8/long/rp10_vs_rp9.txt: 9 pins, 7 parts; the new ADS7128 at
  0x10 with ADDR open); **build/pl_tap13.json** = pl_tap12 + the TRIG block to the NW pocket, U1204/C1217-C1219/R1205/R1206 by
  J1201, TP1402/TP1403 by U1407. The hops helper builds pl_tap14+ on it. Its firmware/gateware sub-helper is running; mech,
  silk, thermal and the planned build follow.

- **Router experiments, final:** base 114 -> 58 (neg) / 68 (negpop, NEG_POP 1.5 M, 8666 s); long-first (LONG_POP=4,
  LONG_FIRST=1) first pass 132, neg 62: neither knob wins, both stay off. Their finished trial children (PGIDs 4090394,
  73603, hung in Save after the fork, about 16 GB) were stopped at 09:00 at the coordinator's request (build/la7/stop_c1.log).
- **The hops helper's flag on pl_tap13 + rp10's planned build** (build/trials/hops_b13n, its knobs off): 3 tracks_crossing,
  +1V2_VCCA against +2V5_AUXA on In2 by the FPGA (router x 37.4-45.8, y -8.9 to -9.3), new with rp10 (sent to the long-nets
  helper); a +5V hole_to_hole at (52.3, 2.2) from its tree lacking the via-spacing fix. The hops helper reports CPout and
  SQ_N joined; OUT0's escape walled OUT1_N and was reverted.
- **The coordinator (09:00): no new campaigns until it has talked with the owner.**

- **09:20 build/ pruned (the data disk was full): 7.4 -> 3.2 GB.** Lists in build/la8/prune/:
  - trials_removed.txt: 121 .kicad_pcb/.pkl files over 1 MB in 74 finished trial dirs (1.40 GB). Logs, drc.json and gates
    kept. Kept whole: every p30* trial, dense_final, ccol_final, la8_viaspace, hops_*, anything touched in the last 2 h.
  - campaign_removed.txt: 51 boards and parks (0.47 GB): la4_p0, la6_p0, la7_p0, la7_c3's partials, la7_c1 s1/s2,
    la7_c2 s1/s3, the old c*/t*/r* campaigns, and the first-pass snapshots of la7_c1/s3 and la7_c2/s2. Kept: la7_c1/s3's
    and la7_c2/s2's final boards, all of la7_c4 (final, neg.kicad_pcb, first).
  - la7_removed.txt: 22 boards and parks (0.22 GB): the experiments' and the pair A/B's first passes, neg2s and gate boards,
    the ground-via runs' boards (gnd/p1, gnd/r1, gnd/ftest).
  - Trees (2.38 GB): build/la8/tree (my dev tree; its changes are in live gen/ and build/la8/patches) and the P30 VT
    helper's tree, tree2, tree3 (tree4 kept: it matches what was installed).
  Placement JSONs, make_* scripts, frozen_hw_rp*, analysis JSONs, patches and every helper's working dirs are untouched.

- **The owner's decision (09:40, via the coordinator), verbatim: "Do your recommendation. I'd like to keep all of the
  things on the ECP5 board and would rather do D (the second opinion auto router) then C (8 layers and redo 3D work, which
  the Costas board may already have done)."** So: no features off; no new full campaigns; the two helpers finish their
  items (they carry over to any stack); **D now:** a Freerouting second-opinion test on la7_c4's best board with all
  existing copper locked, only the leftover signal nets unrouted, P29/P30 zones and the protected boxes as keepouts plus
  the In2 via ban, headless (fixed passes, time cap, at most 4 threads, nice 10), SES imported and gated (DRC, --in2,
  --gnss-keepout, --return-vias, pair_skew, dc.py): is our router the bottleneck or is the board full on 6 layers?
  **C after D:** the coordinator's scoping agent plans an 8-layer stack (read-only, from CostasLink-FMC's JLC 8-layer
  work); the stack is not changed here.

- **09:50 the Freerouting helper (mine, the coordinator's OK as a third; logs "(Layout agent 8, Freerouting helper)"):**
  D on a copy of la7_c4 s3 in build/la8/freerouting/ (jar, work, result): all copper locked, only the leftover signal nets
  routable, P29/P30/In2 keepouts, nice 10, at most 4 threads, about 2 h; then gates.sh, dc.py, kinds.py on the result.

- **10:00 rail_escapes fix in live gen/routes.py (the long-nets helper; md5 517d2a01, from 2593adb9;
  build/la8/long/rail_escapes.diff):** +2V5_AUXA tries V-W first; every run, stub and the T-U piece is checked against
  the function's earlier runs ("copper: rail escape refused: ..."). rail_escapes' output byte-identical on pl_tap7-12;
  planned build w4_final (pl_tap13 + rp10) clean: 0 refused, pcb_check 0, --in2 known 2, gnss/return vias pass, dc.py
  11/11. **Running: build/campaign/wb_r1/s1 (PGID 280356)**, one full route for part B (bridge no-fills, the F/In2
  crossing rule): asked the coordinator whether it may run under "no new full campaigns".

- **10:10 parity:** tools/rebuild_dump.py pushed to the pod (shared, identical). firmware/src/sensors.c differs (ECP5 newer:
  C2's second ADS7128): the long-nets helper makes it board-conditional and pushes it (both boards' make test), or reclasses it
  as forked. Also differing, newer on the pod's side, not ours: docs/SIMULATION_PLAN.md, sim/PATH_MODEL.md,
  sim/pi/cases_pod.py. Neither repo's parity_status.json has P30's status. The coordinator keeps wb_r1 (its result: in
  pieces, bridge_copper's fractions before/after, P2f/P3/P4 on that copper).

- **10:20 the 8-layer plan: docs/STACK_8LAYER_PLAN.md** (the coordinator's scoping agent): JLC08161H-7628 (the same 7628 under
  F/B, so F/B geometry and region models carry over; rails to In4), about 18-26 of the 37 always-failing nets freed (+/-50 %),
  48-74 agent-hours; its §6 runs the cheap checks first. **Hold all ECP5 final-copper EM (P29, P30 final, bank job 3) and the
  final PI until C is decided** (S2h told). **D's result goes straight to the coordinator** (the Freerouting helper told): it
  decides whether C's §6 steps 2-4 start (2D solves, the thermal check, a 3 h 8-layer routing trial).

- **10:40 the long-nets helper's part A, done (its hand-back; files build/la8/long/):** rp10 (U1204 ADS7128 + C1217-C1219 added;
  R404, R1553, R1554 removed; U107.P16 = MON_SEL; U407.17 PA6 = ADC_FTUNE; ERC 0, pin audit PASS, net_check 209/209);
  pl_tap13 (TRIG block to the NW pocket, U1204/R1205/R1206 at J1201, TP1402/1403 by U1407; thermal 3.49 / 6.07 / 1.41);
  mech cover rebuilt (J1401 mating clearance 3.40 mm), J1401's silk; firmware make test 10,696 / 0 failures, STM32 -Werror;
  gateware 45F_5g seed 3 timing met (dp 131.2 / 125, sys 73.9 / 62.5), tests 10/10; MON_SEL polarity fixed with
  test_mon_sel_csr_to_channel. **Not done: the sensors.c push to the pod was denied by the permission check** (raised with the
  coordinator; not worked around). CC1/CC2 never had ESD parts (only the 10 k into U1204): an addition needs approval.
  live routes.py md5 7616f98a (rail_escapes fix + the hops helper's HOP_PLAN).
- **Part B, first numbers** (sim/thermal.py now takes $THERMAL_BRIDGES from build/la8/long/bridge_copper.py): la7_c4 s1 as laid
  P2f 2.70, P3 10.04, P4 1.74; with the F/In2/B no-fill areas refilled P2f 3.57, P3 5.69, P4 1.35. The B code
  (build/la8/long/bridges_B.diff; DRONECHIRP_BRIDGE_FB, DRONECHIRP_BRIDGE_LAYERS) is not installed live yet; wb_r1/s1 (PGID
  280356) and wb_plan are running from the helper's tree_b. Part C (the corridor) waits. The helper has handed back, so it
  must be resumed (SendMessage to it) for B's install and C.

- **Coordinator (10:55):** sensors.c left as it is (the denied push is with the owner; no work-round); **CC1/CC2 ESD approved**
  (a low-capacitance TVS at J1201, >= 5.5 V working, a BOM part: a second USBLC6 or a 2-channel TVS) -> rp11 + a new
  placement; **the fw/gw sub-helper's test changes need evidence before they stand** (the VBUS ramp allowance +5 -> +12 mA:
  show the simulator's source of the 7 mA and the cap logic unchanged, else fix the simulator; the 4 whole-cycle waits: each
  must still fail on its planted fault); **part B approved for install once wb_r1 confirms it on routed copper.** All passed
  to the long-nets helper (resumed), then part C.

- **11:05 the hops helper's hand-back:** the clock column's six hops are planned copper (live gen/routes.py HOP_PLAN from
  gen/hop_plan.json, md5 83d2d62d, made by build/la8/hops/make_hop_plan.py; knobs DRONECHIRP_HOP_PLAN=1, HOP_FEED_W=1.0,
  HOPS_CPOUT=1, HOPS_SQN=1, HOPS_OUT0=0, OUT0_INNER=0; keyed on pl_tap12's R712.1 spot, so pl_tap12/13 only): +3V3_PLL
  61.1 mm 7 vias, dc.py 0.434 %; +3V3_RF to U104 / U101 / U203 / U303 (the U303 hop's 0.2 mm via pair merged), worst
  0.578 %; +3V3_DLY 130.5 mm all outer, 0.706 %. 1.0 mm outside the column box, 0.6 inside. On top: CPout kept (planned
  into C121.1), SQ_N kept (two vias; SQ_P's run 0.15 mm lower; +3V3_RF's U101 run 0.15 mm east; SQ_N/SQ_P now In2 / F:
  check pair_skew). U104 OUT0's escape split OUT1_N: reverted (default off). Final planned build build/trials/
  hops_gate13c (pl_tap13 + rp10): 0 refused, 0 hop-plan refused, pcb_check 0, --in2 Q2/Q2_N only, gnss 0, return vias
  pass, dc.py 11/11, branch 0; pieces against its base: only CPout 4 -> 3. Not started: (1b) DLY_IN/OUT, U104 IN1, DCLK_DECL;
  (2) OUT1_N, OUT3_P. live routes.py md5 7616f98a; gen/hop_plan.json must be added to git with it.

### 15.5 Hand-back (2026-11-27, about 11:10)
- **Running, each reporting to the coordinator ("main") once layout agent 8 is gone:**
  - the Freerouting helper (D): build/la8/freerouting/, a copy of la7_c4 s3, Freerouting at nice 10 / <= 4 threads;
    its result goes straight to the coordinator.
  - the long-nets helper: CC1/CC2 ESD (rp11 + a new placement), the evidence for the fw/gw test changes (VBUS +12 mA
    bound, 4 whole-cycle waits), part B's install after wb_r1, then part C (the corridor).
  - build/campaign/wb_r1/s1 (PGID 280356; stop with kill -- -280356): the long-nets helper's one route for part B.
- **Held:** all ECP5 final-copper EM and final PI (S2h holds them until C is decided); the sensors.c push to the pod (the
  owner decides; don't work round the denial); new full campaigns (the owner's D-then-C order).
- **Live gen/ now has** (beyond la7_c4's tree): the hole rules (gen/holes.py), the In2 rule, the repair guard and
  neg.kicad_pcb, route()'s via-spacing rule, Router.lay's close-via merge, tidy's covered-stub removal, negotiate's
  NEG_SAVE dump, CCOL_ESC, vt_plan (pl_tap9-12), rail_escapes' check, HOP_PLAN (gen/hop_plan.json); tools/launch_check.py's
  partner-via rule and tools/rebuild_dump.py are pushed to the pod.
- **The newest inputs:** build/pl_tap13.json + build/frozen_hw_rp10 (rp11 coming, with the CC ESD). The next campaign
  (whenever it is allowed): those + live gen/ in a frozen tree, the kept settings + POWER_CLASS=1, SNAP, GND_FINAL=1,
  PAIR_ROUTER=pairs, 3 seeds (build/la8/launch_c4.sh as the model), part B's bridge rules once installed.
- **Open, in order:** D's verdict -> C's §6 checks (docs/STACK_8LAYER_PLAN.md); items (1b) and (2) of the clock column;
  item 6 (USB_DM_F, VBUS_S, HMUX_OV2, G1_INJN); part C's corridor; the copper_edge item at the slot (69.0, 24.0);
  --in2's Q0 (its N via in the +2V5_CML In2 pour) and CLK_SM's one foreign via (C507-Pad1); U411's paddle at 2 vias;
  the release requirement (15.3).

### 15.4 State for whoever picks this up (08:05)
- **Running:** the hops helper (items 1-2: the clock column's +3V3_PLL/RF/DLY hops, then CPout, SQ_N, the DLY/IN1/SQ pairs,
  DCLK_DECL, then U104's output pairs; its tree build/la8/hops/tree; may write build/pl_tap13.json); the long-nets helper
  (A: item 4's approved changes -> build/frozen_hw_rp10 + a new pl_tap, firmware/gateware with tests and the MON_SEL fix;
  B: bridge no-fill areas on F/In2/B, the crossing-layer rule, sim/thermal.py from board copper; C: the corridor). Both
  report to layout agent 8 by hand-back. Item 6 (USB_DM_F, VBUS_S, HMUX_OV2, G1_INJN) is parked, unassigned.
- **No campaign running.** la7_c4 (55 / 56 / 54) is gated; la7_c3 lost (repair crash, fixed).
- **Live gen/ has, beyond la7_c4's tree:** CCOL_ESC (clock helper), vt_plan round 4 (pl_tap11/12 keyed), the via-spacing
  rule in router.py (VIA_SPACING), Router.lay's close-via merge (HOLE_MERGE, a backstop), tidy's covered-stub removal,
  negotiate.py's NEG_SAVE dump fix (tools/rebuild_dump.py); tools/launch_check.py's partner-via rule (pushed to the pod).
- **la7_c5, when items 1, 2, 4, 5 land:** the newest pl_tap + rp10, live gen/ in a frozen tree (as build/la8/c4tree was made
  by build/la8/launch_c4.sh), the kept settings + POWER_CLASS=1, SNAP, GND_FINAL=1, PAIR_ROUTER=pairs, 3 seeds; gate with
  build/la7/gates.sh (build/la8/wait_c4.sh as the model); classify with build/la8/kinds.py; report the mix to the
  coordinator before launching. Expect Q2 coupled (it couples on pl_tap12 + live code), --in2 down to Q0's and
  CLK_SM's foreign-via items, hole_to_hole 0, track_dangling 0.
- **Release:** §15.3 (reproducibility from git), P30 rerun on the final copper by S2h (lanes passed on p30e / p30g: 107.7 /
  111.0 dB), thermal re-judged with the board-extracted bridge copper.

### 15.3 Release requirement: the final board from git alone (coordinator, 2026-11-27 01:15)
build/ is git-ignored (only a few design JSONs are excepted), but today the final board would depend on: the placement
lineage (build/pl_tap6b/7/8/9.json, each made by a build/la7/*/make_pl_tap*.py from the one before), the frozen netlist
and library sets (build/frozen_hw_rp8, rp9), the campaign and gate scripts (tools/route_campaign.sh is tracked;
build/la7/gates.sh, wait_c*.sh, build/la8/* are not) and any frozen code tree a campaign ran from. Before release, not
mid-campaign:
- the final placement into a tracked file (hardware/placement_final.json or gen/), with ONE make script in tools/ that
  rebuilds it from the generated base placement through every step (the make_pl_tap* chain folded in, in order);
- the frozen netlist and footprint library of the final hardware set into hardware/ (hardware/checks/netlist.net is the
  live one; the frozen copy goes beside it under its own name);
- the gate script into tools/ (tools/gates.sh), and any frozen-tree code diff folded into gen/ (the board must build
  from gen/ as committed, not from build/la8/tree);
- the exact recipe in docs/LAYOUT.md: the env knobs (every DRONECHIRP_* the seed ran with, from /proc/<pid>/environ or
  the seed log), the seed, the placement file and its md5, the hardware set, and each post-pass in order (negotiation,
  the limited repair, prune/sweep, widening, return vias + the final ground-via pass, stitching, tune, silk, fill, tidy);
- then a clean rebuild from a fresh clone, compared with the frozen board (track/via dump identical, or explained).

## 16. Layout agent 9 (2026-11-27, from about 11:45; option C, docs/STACK_8LAYER_PLAN.md §6; updated as results land)

### 16.1 Running (stop with kill -- -PGID; each PID file holds the process-group id)
- **Nothing** (about 15:20). The A/B (build/campaign/la9_ab{6,8}/s{1,2}, PGIDs in each s*/pid) and its gate waiter
  (build/la9/ab/wait_ab.pid) have ended; the clusters helper has handed back (16.c).

### 16.2 Done
- **Step 2 of §6, the 2D solves on JLC08161H-7628** (sim/em_lib/stacks.py, new, shared and pushed to the pod; data in
  sim/em_lib/data/lines_JLC08161H-7628.json, 132 solves, and lines_JLC06161H-7628.json, the relief contrast). Real
  dielectrics: 7628 0.2104 mm (er 4.40), 0.2 mm cores (er 4.36, +-0.2 carried), as xsec.MATERIALS; mask on F/B.
  - **F/B unchanged:** the 8-layer solves equal the 6-layer library to the last digit (CPWG 0.29/0.25 52.685 ohm, DCU
    pair 0.20/0.15/0.35 98.048 ohm, 0.15 mm 67.024 ohm, B 52.686 ohm; also at 5 and 12 GHz). Output feed 0.15/0.25: 69.3.
  - **In2 and In5 50 ohm: 0.17 mm** (0.169 with the fill 0.20 off, 0.177 with none); 0.15 mm is 52.8-54.1 ohm; eeff 4.49
    at 1 GHz, 4.36 at 5 GHz (pair_skew's 4.40 stands). In5 mirrors In2 within 0.01 ohm.
  - **In2 and In5 100 ohm pairs: 0.12 / 0.15** (101.0 ohm, the fill 0.35 off; Zcomm 34), or 0.14 / 0.20 (100.4), 0.15 /
    0.25 (100.9). Core er +-0.2: +-0.6 ohm on 50, +-1.1 ohm on 100.
  - **In2 across a slot bridge, In3-In6 cut:** 50 ohm at 0.28 mm (0.24 mm: 54.2; 0.15 mm: 66.1).
  - **F over an In1 relief** (In2 0.426 mm down): 0.29 mm 66.3 ohm against 70.6 on 6 layers; 0.6 mm 49.2 against 54.9.
  - stacks.py is the per-board stack config (BOARD_STACK by repo name; DRONECHIRP_LAYERS=8 selects the 8-layer table for
    DroneChirp-ECP5 only). Nothing in the 6-layer flow reads it; `stacks.py check` asserts its 6-layer table is
    xsec.STACK. xsec.py, lines.py, rf_lines.py and gen/ are unchanged.
- **Step 3, thermal on 8 layers** (sim/thermal.py, forked: DRONECHIRP_LAYERS=8 adds In5/In6 to sheet(), the 8-layer body
  copper BODY8, and the bridges' 8-layer copper from the measured 6-layer fractions with THERMAL_BRIDGE8=strip|width and
  THERMAL_IN4_CENTRE; unset, the 6-layer output is byte-identical: build/la9/thermal/base6_after.txt). On wb_r1's measured
  bridges (part B's no-fills), pl_tap14, --zone-h 4.30,4.30 (files build/la9/thermal/*.txt):

  | case | P2f (4.6) | P3 (7.0) | P4 (1.5) | P1 | P2 |
  |---|---:|---:|---:|---:|---:|
  | 6 layers (reference) | 3.43 | 5.56 | 1.39 | 6.95 | 6.22 |
  | 8, width step (In3 cut), In4 0.3 on the centre bridge | **2.38** | **4.57** | **1.23** | 5.73 | 4.77 |
  | 8, width step, In4 0.5 | 2.54 | 4.66 | 1.22 | 5.66 | 4.60 |
  | 8, width step, In4 0.5, body copper low | 2.56 | 4.17 | 1.26 | 6.12 | 5.29 |
  | 8, width step, In4 0.5, body copper high | 2.95 | 5.57 | 1.20 | 5.42 | 4.39 |
  | 8, In3 strips (x6 In2), In4 0.3 | 3.40 | 6.57 | 1.30 | 5.80 | 4.62 |
  | 8, In3 strips, In4 0.5 | 3.50 | 6.63 | 1.30 | 5.77 | 4.75 |
  | 8, In3 strips (x4, shared), In4 0.3 | 3.07 | 5.89 | 1.28 | 5.74 | 4.56 |
  | 8, In3 strips, body low | 2.52 | 4.09 | 1.36 | 6.31 | 5.22 |
  | 8, In3 strips, body high | 3.78 | **7.45 (over)** | 1.28 | 5.71 | 5.32 |

  P2f passes in every variant. Heater power (flight, prop wash, cover, 4 loops): 7.15 W on 6 layers, 7.98 (width) /
  8.32 (strips) on 8; loops 1-2 then sit at their 2 W limit in prop wash (on 6 layers only loop 4 on a hot day); the
  spread is better, 27.5 -> 22.7 C. **The width step (In2 0.28 mm over the 3 mm slot, In3 cut) is the bridge option.**

### 16.c Clusters helper (Layout agent 9's; from 2026-11-27 about 12:20; logs "(Layout agent 9, clusters helper)")
Placement and planned-copper fixes for the clusters that never routed even with two extra free layers
(build/la8/freerouting/result/compare.txt): the clock column's open pairs and pin-walled nets, the GNSS strip / FF row,
HEAT3_I, SNS_SDA. Work dir build/la9/clusters/ (gates.sh = build/la8/long/gates.sh pointed at build/trials and
build/la9/clusters/gates_NAME, default base la9c_b0; launch.sh = load-gated trial_run.sh with rp11, PAD_VIAS=1,
POWER_CLASS=1; fpcmp.py BASE_LOG NEW_LOG compares two first passes; cyck.py the courtyard check).
- **Running:** nothing (hand-back about 14:55).
- **Final gate la9c_g18** (pl_tap18 + routes.py 040eaba6, TRIAL=NONE; build/la9/clusters/gates_la9c_g18/summary.txt):
  0 refused / conflict, 0 hop-plan refused, branch 0 over, pcb_check --placement 0, --in2 Q2/Q2_N only, --gnss-keepout
  and --return-vias pass, dc.py 11/11 (PLL 0.434 %, RF 0.580 %, DLY 0.707 %); local-net stage: only the base's three;
  pieces against la9c_b0: U201-CLK, IN1_N, SQ_N whole; +3V3_RF 36 -> 37 planned groups (C1438.1's fan-out stub; the
  rail is in pieces after both first passes alike, the same six FIRST PASS lines).
- **U1205 (the CC TVS) turned 90 in place** (a candidate, build/la9/clusters/pl_cand_u1205r90.json, trial la9c_tu1205):
  USB_CC2 whole, USB_CC1 then walled at U1205.3 (187 steps): turning it only swaps the two; it wants another spot.
- **First-pass A/B (the one pair): la9c_fp14 (pl_tap14) 100 in pieces -> la9c_fp16 (pl_tap16 + routes 686e248a) 103**
  (build/la9/clusters/fp14_vs_fp16.txt, fpcmp.py). Whole now: U201-CLK, IN1_N, SNS_SDA, SNS_SCL (+ EMMC_D0/D6, INITN,
  PROGRAMN, MON_SEL, DET_REF, +1V2_HTX, +VIN_BUCK); newly in pieces 15. Read from the stamps: (a) the DLY_IN_N U105-end
  line (CLU_ESC) let the pair router get further, but both legs then failed at the clock-column end (C150.2 / C151.2:
  +3V3_RF, CPout, +3V3_PLL's planned track) and DLY_VBB crossed on F round R506, walling Net-(U501C--), its pair via
  walling +2V5_CML at R431.1 (and DLY_D7 by U105): the entry is now off by default (DRONECHIRP_CLU_DLYIN=1);
  (b) R1014/R1015 under their DC blocks (pl_tap16) freed C138.1 but OUT1_N was then walled at U104.12, and P2C_CLK ran
  up B at x 31.5-32 into the FPGA's F1/G2 corner: F9PA_READY, F9PB_READY, JTAG_TCK newly walled: taken back in
  pl_tap18; (c) the rest (ISNS_DLY at C160.1 by SNS_SDA's new run, SD_D0_J, TELEM_CTS, TP_CLK, ISNS_5V, +1V2_HRX,
  R512/C504) is the sequential pass's reshuffle, one seed.
- **Final placement build/pl_tap18.json** (md5 ea2ef338; make_pl_tap18.py from pl_tap17 from pl_tap16 from pl_tap15):
  pl_tap14 + 6 passives: R1205, R1206, C1218 (U1204: SNS_SDA), R122 to F (IN1_N), R1431 + C1435 east of U1405 by C1436
  (DCLK_DECLR: trial la9c_t17 whole, with DCLK_DECL, DCLK_CRMS, DET_CLK, DCLK_IN, DCLK_VINM, G1_VT). Thermal 3.43 /
  5.56 / 1.39 on pl_tap15-18.
- **Bases:** la9c_fp14 = pl_tap14 + rp11 + live code bd2d6daf, first pass only (TRIAL_FULL=1 DRONECHIRP_FIRST_ONLY=1
  PAIR_ROUTER=pairs GND_FINAL=1 seed 1, stamps): 100 in pieces. la9c_b0 = pl_tap14, TRIAL=NONE: gates 0 refused,
  pcb_check 0, --in2 Q2/Q2_N only, gnss and return vias pass, dc 11/11. (la9c_base, pl_tap14 with trial_run's default
  DRONECHIRP_TRIAL=@bga, is not a gate base: its @bga escape routes fail --return-vias 66 / --in2 7.)
- **fp14, the clusters:** with HOP_PLAN / HOPS_ESC live, SQ_N, CPout, OUT0_P/N, DCLK_VINM, DCLK_DECL, GNSS_EN and HEAT3_I
  come out whole. Still in pieces: U201-CLK, SNS_SDA, IN1_N, DLY_IN_N, DLY_OUT_P/N, OUT1_N, OUT3_N, REF_MON_P/N,
  DCLK_DECLR, G1_INJN, R520-Pad2 (and USB_CC2 at the new TVS U1205.5, DLY_D4/D5 at U105's control bus).
- **Placements on the way** (pl_tap18 above is the result):
  - build/pl_tap15.json (md5 b2ad4963; make_pl_tap15.py): R1205/R1206 (MON_CC1/2's 10 k) under U1204's pins 15/16,
    C1218 (CC_ADC_DECAP) by its pin 8 (SNS_SDA); R122 (IN1_N's 1 k) B -> F west of U104 pin 4.
  - build/pl_tap16.json (md5 c5239c5c; make_pl_tap16.py): R1014/R1015 (P2C_CLK's 49.9 ohm terminations) from 2.5 mm
    south of their DC blocks C137/C138 to under them (OUT1_N at C138.1): taken back in pl_tap18 (above).
  - build/pl_tap17.json (md5 7ee0d980; make_pl_tap17.py): R1431/C1435 east of U1405 (DCLK_DECLR).
- **gen/routes.py** 040eaba6 (686e248a in la9c_fp16 / la9c_g16b; from bd2d6daf; backup build/la9/clusters/routes_before.py, diff routes_clu.diff):
  CLU_ESC (U201-CLK C203.2 -> U201.6 on F; IN1_N pin 4 -> R122.1 on F; IN1_P's la9c_fp14 start to a via at (45.70,
  65.10); DLY_IN_N U105.5 -> R151.1 on B under R150, off by default since fp16: DRONECHIRP_CLU_DLYIN=1), CLU_LINES (SQ_N's In2 run between
  its two HOPS_ESC vias), CLU_GND (two GND return vias for those vias), all keyed on pl_tap15's C1218.1 and their own
  pads (pl_tap14 and older: not laid, "not where the entry's placement stands it"); DRONECHIRP_CLU=0 = off.
- **Trials:** la9c_t15 / la9c_t16 (DRONECHIRP_TRIAL = the clusters' nets on the planned copper): U201-CLK, IN1_N,
  DLY_IN_N, SQ_N whole by plan; MON_CC1/2, SNS_SDA, SNS_SCL, DLY_IN_P/N, DLY_VBB, DCLK_VINM, P2C_CLK and OUT1 (as pairs),
  P2C_BIAS whole; DCLK_DECLR and USB_CC2 still walled (below). la9c_g16 (pl_tap16, code b5bf0077 without CLU_GND):
  gates as la9c_b0 except --return-vias 2 (SQ_N's two vias, now kept: hence CLU_GND); pieces against b0: U201-CLK,
  SQ_N, IN1_N whole, DLY_IN_N 3 -> 2 groups, +3V3_RF 36 -> 35, IN1_P left by the local-net stage (hence its entry).
- **Left, with the mechanism (not fixable by passives alone; proposals in the hand-back):** G1_INJN (no via spot west of
  R814.1: R1406 on B, Q2's In2 ban, +2V5_SMP's U1401 feed); USB_CC2 (U1205's CC2 pin faces USB_D's planned lines);
  R520-Pad2 (the 60 mm heater link from R521 in the GNSS strip: LOOP0 and +2V5_SMP's B hop round R521.1, no via room);
  REF_MON, OUT3_N, DLY_OUT (long pairs walled at both ends: corridors); OUT1_N (both ends: P2C_CLK's terminations
  south of C137/C138, and U104.12 by OUT1_P / J106 / +5V_HEAT); DLY_IN (the C150/C151 end, then U105's VBB knot).

### 16.3 Net classes and the DRC rules (12:25-12:50; the coordinator's decisions; re-added after 16.c's rewrite)
- **Probes** (build/la9/netclass/probe.py, one DRC run a net, since KiCad stops a violation type at 199 items): every
  class but GND and RF resolved to Default; DIFF bound nothing (routes.write_classes wrote the pairs as "LO").
- **Fixed in live gen/:**
  - project.py PATTERNS as anchored wildcards; build/la9/netclass/check_patterns.py checks each class's set against
    what the old regexes meant, and that no net is in two classes;
  - write_classes writes "DIFF": ROUTE_PAIRS' legs less RF, 86 nets;
  - Power_VIN clearance 0.15 mm, the basis IPC-2221B B2 (16-30 V: 0.1 mm); VIN is 6.0-25.2 V;
  - the "U1302 pin to pin" rule at 0.15 mm;
  - "Pair to pour" 0.20 mm (PAIR_POUR), derived from 117 2D solves (stacks.py --set pour; the table is in
    SIMULATION_PLAN §5, the ECP5 copy, not pushed).
- **Re-probed:** every class binds. wb_r1 refilled with all of it: DRC as before the fix (3 dangling, 103 unconnected);
  U105.3 and U1403.9 joined.
- **md5s:** project.py fac6ceca. routes.py bd2d6daf after my DIFF edit; 040eaba6 after the clusters helper's CLU
  entries (keyed on pl_tap15+).
- **Open:** the 6-layer inner pairs: 0.20-0.22 mm legs coupled at 0.15 mm on In2/In3 are 78-87 ohm; 0.15 mm legs
  uncoupled are 2 x 57.8 ohm. A 0.15/0.15 coupled pair there is 93.9-96.8 ohm, in spec.

### 16.4 The C routing A/B (12:31-15:15): the decision point
- **Setup:**
  - identical inputs: pl_tap14 + frozen_hw_rp11, the kept settings (launch_c4.sh's) + POWER_CLASS=1, SNAP,
    GND_FINAL=1, PAIR_ROUTER=pairs, repair 600 s, seeds 1-2;
  - one code tree copied twice: tree6 is live gen/tools at 12:25; tree8 is tools/route_l8tree.py --stack jlc7628;
  - both trees carry the same project.py (fac6ceca).
- **What tree8 differs in:**
  - router layers F, In2, B, In5, In4; signals pay 5.0 a step on In4; the rails (ANY) and the power hops (OUTER) put
    In4 first;
  - In1, In3 and In6 are planes; the supply pours are on In4;
  - HOP_PLAN is off (the hops are searched); antipads are off; the pair and In2 widths are the 6-layer ones;
  - the bridges have no fill on F and In2-In6.
- **Results** (build/la9/ab/table.txt, compare.txt, pair_inner_ab.txt):

  | seed | first pass | log, final | DRC-gap nets (R / signals) | tracks / vias | DRC viol. / unconn. | --in2 | return vias | pair_skew FAIL | dc PASS | P2f / P3 / P4 |
  |---|---:|---:|---|---|---|---:|---:|---:|---|---|
  | 6/s1 | 95 | 45 | 57 (12 / 45) | 15599 / 3994 | 8 / 96 | 13 | 33 | 3 | 6/8 | 3.82 / 5.96 / 1.37 |
  | 6/s2 | 95 | 43 | 54 (13 / 41) | 15686 / 4007 | 8 / 103 | 12 | 62 | 6 | 6/10 | 3.33 / 5.52 / 1.39 |
  | 8/s1 | 74 | 42 | 47 (9 / 38) | 13919 / 3599 | 4 / 88 | 13 | 13 | 1 | 5/8 | 2.16 / 3.81 / 1.15 |
  | 8/s2 | 73 | 41 | 46 (10 / 36) | 14095 / 3733 | 3 / 84 | 13 | 14 | 1 | 3/8 | 2.59 / 3.83 / 1.15 |

  - --gnss-keepout passes on all four.
  - Thermal is each board's own measured bridges (8 layers: the width step).
  - dc's 8-layer FAILs are +3V3_PLL 1.007 % and +3V3_RF 1.072 %, from the searched hops rather than HOP_PLAN's feeds,
    plus +5V, which is in pieces on every board.
- **By kind (R / Pr / L / P / C):**
  - 6 layers: 12/11/11/8/15 and 13/6/15/8/12;
  - 8 layers: 9/10/12/6/10 and 10/7/11/8/10.
- **By cluster:**
  - the 8-layer gain is in the E face power (10/7 -> 5/4), under the BGA (3/8 -> 0/4), the SDRAM river (4/2 -> 1/1),
    USB and the rails;
  - **the clock column is no better (16/11 -> 18/16)**, and the GNSS strip / FF row 7/9 -> 6/7;
  - the never-routed nets stay in pieces on every board: DLY_IN/OUT, U104-IN1, DCLK_DECLR, G1_INJN, U201-CLK.
  - HEAT3_I and SNS_SDA are whole on all four.
- **Against STACK_8LAYER_PLAN §6 step 4's bar** ("frees fewer than about 15 of the 37"): it frees 6-9 nets at the end
  (about -16 %), against -23 % at the first pass. Negotiation closes most of the first-pass gap on 6 layers.
- **The pairs' inner copper** (pair_inner.py):
  - 6 layers: 392 / 423 mm. Of it, 57 / 58 mm is coupled at 82 ohm (CLK_SM 56 mm, Q2), and 127 / 115 mm is uncoupled
    0.15 mm legs at 2 x 57.8 ohm.
  - 8 layers, at the 6-layer widths: 248 / 344 mm. Of it, 99 mm is coupled at 78 ohm (CLK_SM 45, Q0 38, Q2 15); at the
    designed 0.12/0.15 that would be 100.1 ohm. 14.5 mm is out of spec uncoupled.

### 16.5 Next (for the coordinator and the owner)
- **C's decision** on 16.4's numbers.
- **If C goes ahead,** STACK_8LAYER_PLAN §6 steps 6-12, with item 17 (the heater strings, 3.0 W a group) in the package.
  Also:
  - the 8-layer pair widths (0.12/0.15) and In2 0.17 mm in the pair router and revb_plan;
  - In4 split-plane pours for the clock column's precision rails (to restore PLL/RF under 1 %);
  - an 8-layer antipad plan;
  - the bridge width step (In2 0.28 mm over the slot).
- **On either stack:**
  - the clusters helper's proposals (16.c / its hand-back): U1205's move (an IC move, the coordinator's OK), G1_INJN's
    plan change, OUT1's east-side escapes, DLY_IN's two-end plan, R520-Pad2's heater corridor;
  - pl_tap18 + routes.py 040eaba6 as the next placement and code;
  - the 6-layer inner pairs' widths, if C is declined.

## 17. Layout agent 10 (2026-11-27, 15:10-20:45; the 8-layer conversion, P31; paused for the owner until 2026-12-01 14:00)

The owner chose "8 layers (Recommended)" at the C decision point (16.4); this section converted live gen/ to JLC08161H-7628
(F | In1 GND | In2 sig | In3 GND | In4 supplies | In5 sig | In6 GND | B; docs/STACK_8LAYER_PLAN.md 1.3) and ran the first
real 8-layer campaign. The owner paused all work at 18:50 ("When the results come back, commit, push, and pause your
work for a few days until my credits reset Tuesday at 2pm"): la10_k2 and la10_p13 were left to finish, nothing new started.
Work dir build/la10/. Backups of the code as of 15:10: build/la10/gen_tools_before_la10.tgz, build/la10/routes_before_la10.py.

### 17.1 State for Tuesday (nothing running: every process ended or was stopped by its PID file, 20:40)
- **Campaign la10_k2, the first real 8-layer campaign** (18:37-20:34; pl_tap19 d7a2b598 + build/frozen_hw_rp12 + the
  code of 17.2, routes.py b8584f15 = build/la10/routes_k2.py, every gen/ md5 in build/la10/gen_md5_k2.txt; the kept
  settings + COSTASLINK_IN2_COST=1.6, PAIR_ROUTER=pairs, GND_FINAL, SNAP, repair 600 s; gates per seed in
  build/campaign/la10_k2/s*/gates/summary.txt):

  | seed | first pass | negotiated | final (log) | DRC-gap nets R/Pr/L/P/C | DRC viol. / unconn. | --in2 | return vias | gnss | pair_skew FAIL | dc PASS | P2f / P3 / P4 (measured bridges) |
  |---|---:|---:|---:|---|---|---:|---:|---:|---:|---|---|
  | s1 | 70 | 34 | 34 | 38 = 9/4/9/7/9 | 1 / 78 | 52 | 31 | 1 | 4 | 6/9 | 1.90 / 4.57 / 1.24 |
  | **s2** | 71 | 31 | **31** | **34 = 7/4/8/8/7** | 2 / 74 | 52 | 28 | 1 | 1 | 5/9 | 2.02 / 3.74 / 1.21 |
  | s3 | 70 | 34 | 34 | 39 = 9/4/9/10/7 | 3 / 83 | 52 | 28 | 1 | 2 | 6/8 | 2.23 / 3.91 / 1.21 |

  - **The best board: build/campaign/la10_k2/s2/DroneChirp-ECP5.kicad_pcb** (neg.kicad_pcb and first.kicad_pcb beside
    it). Against Layout agent 9's 8-layer A/B on pl_tap14 (DRC-gap nets 47 / 46) it is 12 nets better.
  - **In pieces on every seed:** the clock column's DLY_OUT_P/N, PMCU_NRST, PMCU_SCL, PPS_GPSDO, DLY_D5, +2V5_CML,
    +2V5_SMP; the GNSS strip's G1_INJN, G0_MQB, G1_TPR, +3V3, +3V3_RF; the E face's HMUX_OV2, ISNS_HEAT, ETH_MDC.
  - **Gates to work on:** --in2 52 on every seed, all on the Q0/Q0_N/Q2/Q2_N lines (the router's In2 runs at 0.17 /
    0.12 mm with foreign vias inside w/2 + 3w: the via ban covers the planned lines; check that in2_routed reaches the
    coupled 0.12 mm legs and the IN2_FIRST lines the router lays); --return-vias 28-31; --gnss-keepout 1 (a G0_D via
    inside can SH702: a P30 tunnel the check does not recognise, or a real one); dc: +1V2_VCCA 1.02-1.36 %, +2V5 1.04-
    1.12 %, +3V3_DLY 1.05-1.17 % (the routed board's feeds differ from the planned build's), +5V in pieces.
- The first-pass A/B **la10_f3 / la10_f4** (DRONECHIRP_L8_COSTS on / off, pl_tap18, seed 1): 71 / 68, left off.
- **la10_p13, the base planned build** (pl_tap19 + rp12 + the hop plan; build/la10/gates_la10_p13/summary.txt):
  **pcb_check --placement 0**, --return-vias pass, --gnss-keepout pass, --in2 the Q2/Q2_N baseline only, 0 refused, 0
  hop plan refused; dc 10/11: PLL 0.617, RF 0.810, DLY 0.889 %, **+2V5_SMP 1.059 % FAIL** (its trunk R1404.1 -> U1403
  takes 7.7 mm of In2/In5 on pl_tap19 with the hop reservations; 0.782 % on pl_tap18, la10_p10: to look at); thermal
  P2f 2.38, P3 4.57, P4 1.23; TJ (the real drain pours) 104.1 / 120.0 C, ok.
- **First passes, seed 1:** la10_k1 85/82/85 (pl_tap18, the 16:03 code, In2 cost 3.0); la10_f1 75 / la10_f2 71 (the
  bridge rule on / off); the first clusters helper's la10_cfb (pl_tap18) / la10_cfn (pl_tap19) 75 / 75 (cfn: USB_CC2,
  OUT1, DLY_IN_N whole; G0_MUX, LOOP1_N, +2V5_CML newly in pieces); Layout agent 9's 8-layer A/B 74/73 (pl_tap14).
- la10_k1 s1 negotiated 85 -> 43 before it was stopped (build/campaign/la10_k1/s1/neg.kicad_pcb, offered to S4).


### 17.2 What live gen/ is now (8 layers by default)
- **gen/stack.py (new):** the stack in one place. DRONECHIRP_LAYERS (default 8; 6 = JLC06161H-7628, the fallback: at
  15:32 its planned build equalled la9c_g18 exactly, la10_p6; the design changes since, the MMCX voids, the collector
  pours, the BSP295 netlist, the SMA DRC rules by reference, apply to both stacks). Router layers 0 F, 1 In2, 2 B, 3 In5
  (In3 on 6), 4 In4 (a signal pays DRONECHIRP_IN4_SIG_COST, 5.0, a step); planes In1/In3/In6; supply pours on In4
  (POUR_ZONE, POUR_DIG); W_IN2_50 0.17, W_IN2_BRIDGE 0.28, PAIR_INNER 0.12/0.15. board_info.PCB_LAYERS follows it.
- **The router and the generator** (router, routing, negotiate, bga, board, routes, antipads, gndfinal, stamps, pairs,
  revb_plan, project): every layer list and cost from stack.py; ANY/OUTER put the rails on In4; In3/In6 solid planes,
  In4/In5 GND fills; launch voids and the bridges' no-fill areas on every inner layer (the width step: In3-In6 cut).
- **The In2 rule on 8 layers:** the via ban only (in2_line_keepout; pairs.in2_keep counts through items only); the In2
  50 ohm lines are 0.17 mm (revb_plan.W_RF_IN2); in2_routed bans vias round the coupled 0.12 mm legs too; FAST_VIA_NEED
  1.32 mm (the antipad floor).
- **Pairs:** pairs.py per-layer leg widths (geometry(w_layers=)): 0.20/0.15 on F/B, 0.12/0.15 on In2/In5
  (routes.PAIR_W_LAYERS). DLY_OUT, U104 OUT1/OUT3 and REF_MON may use In5 (PAIR_L8).
- **Bridges:** bridge_width_step widens any In2 50 ohm line over a bridge to 0.28 mm (none crosses today);
  DRONECHIRP_BRIDGE_FAST_F=1 keeps the fast nets on F over the bridges, **off by default** (first-pass A/B la10_f1 75 /
  la10_f2 71 in pieces: with it U104 OUT0/OUT1/OUT3 and RX2 could not all cross the centre bridge on F).
- **Antipads, the 8-layer rule (S4's via models, the coordinator):** antipads.rule8. F-In2 (and F+In2+B, B-In5) fast
  vias holed on every layer they don't join, In1/In6 included: target 0.8 (the far reference plane 0.9), floors 0.7
  (0.8) (DRONECHIRP_ANTIPAD8_F2IN2, _REF, _MIN, _REF_MIN); F-In5, B-In2, In2-In5: 0.6 everywhere not joined (In2-In5's
  In4 0.7); F-B unholed. gndfinal.hole_of reads it. Q2's ground via is a 0.3/0.15 at (Q2.x - 0.33, Q2_N.y + 0.42),
  0.89 / 0.97 mm from the pair's vias (revb_plan; the only spot build/la10/tools/via_spots.py found).
- **The precision rails on In4 (dc 11/11):** +3V3_PLL/RF/DLY are laid from **gen/hop_plan8.json** (HOP_PLAN, on by
  default; frozen from la10_p11's search on pl_tap19 by build/la10/make_hop_plan8.py; keyed on R494.2 and each hop's
  end pads), widened outside the clock column to PREC_FEED (PLL/RF 1.2, DLY 1.5 mm), kept 0.6 mm inside it (its via
  spots) with In4 feed pours along them (PREC_POUR: 2 mm pieces, each its own priority from 10 up, kept 0.75 mm off
  ground vias). A search (no plan, or a plan refused) is In4-first (PREC_COST) at the class width, with the OUTER
  fallback. Every power hop on 8 layers keeps off the late planned escapes' via sites and runs (_prec_reserve:
  DENSE_LATE_ESC's vias, CLU_GND, CLU_LINES, PREC_SITES) and off In2/In5 (F, B, In4; all layers only as a last resort).
- **Heater pass devices (the coordinator's decisions, 16:45-17:10):** BSP295H6327 on the Q50x footprint, U501 on
  +5V_HEAT, R_G 220 ohm, the CRCW1206 0.75 W sense, 1.5 ohm strings for release (DRONECHIRP_HEATER=1r2 an option, not for
  release; 17.h). **routes.collector_pours** (DRONECHIRP_COLL_POUR): a B.Cu drain pour of about 100 mm2 round each tab,
  the best rectangle off every other B pad, the slots and the bridges, laid before routing. Hardware snapshot
  **build/frozen_hw_rp12** (netlist md5 1e1152ea).
- **MMCX (S4's model, the coordinator's approval):** gen/rf_launch.MMCX_VOIDS (J1003, J1004, J1401, J106, J1402-J1407,
  J702, J802): no fill within 1.6 mm of the pin on In1-In6 and B, F pour 1.2 mm off; J1003/J1004 (TX2 direct ports):
  routes.mmcx_necks, a 0.12 mm neck 1.0 mm past the 1.52 mm pad's edge, then 0.29 mm; TX2_MMCX_P/N in the RF class.
- **gen/project.py:** the 8-layer docstring; "Pairs on the inner layers" (opt 0.12/0.15) and "50 ohm on the inner
  layers" (opt 0.17); the SMA antipad rules bind the four SMAs by reference; the Heater class takes Net-(Q50?-D). The
  DRU parses (a planted bad rule gives 702 items on la10_p0, ours 0).
- **The clusters' planned copper:** gen/clu8.py (100c9b97; routes.py imports it on 8 layers, DRONECHIRP_CLU8) with
  build/pl_tap19.json (U1205 1.2 mm west, the approved move; R1204, TP1201, R431): USB_CC1/CC2 and MON_CC whole, DLY_IN
  whole by plan, U104 OUT1's escapes (17.c).
- **Trial knobs left off:** DRONECHIRP_L8_COSTS (In5 as cheap as B for slow nets): its first-pass A/B on one code
  snapshot, la10_f3 on 71 / la10_f4 off 68 in pieces (pl_tap18, seed 1): no gain, off.
- **Shared code:** tools/launch_check.py reads each board's own stack (pushed to the pod; the pod's three outputs
  byte-identical). sim/thermal.py: THERMAL_BRIDGE8=measured; sim/thermal_passdev.py (the heater helper's standing Tj
  gate) takes THERMAL_POUR_GROUPS (each device's own pour, from build/la10/tools/pour_frames.py).

### 17.3 Tools (build/la10/)
- launch.sh NAME PLACEMENT [VAR=value] (load-gated planned build; TRIAL_FULL=1 for a full one; rp12),
  gates.sh NAME BASE (planned-build gates: pcb_check --placement, --in2, --gnss-keepout, --return-vias, dc.py on the
  live 8-layer sim/pi, pieces, thermal), campaign.sh TAG PLACEMENT SEEDS (the kept settings + COSTASLINK_IN2_COST=1.6, a
  gate waiter), cgates.sh SEED_DIR (routed-board gates: DRC, the three launch checks, pair_skew, kinds, dc, the board's
  own bridge copper -> thermal measured and wb_r1), gate_when_done.sh, make_hop_plan8.py.
- tools/: pieces.py and bridge_copper.py (8-layer copies), reantipad.py (re-lay a routed board's antipads; KiCad
  python), via_spots.py (exact via spots), pour_frames.py (the drain pours for the Tj gate), netdiff.py.
- Thermal command (8 layers, the placement checks): DRONECHIRP_LAYERS=8 THERMAL_BRIDGE8=width THERMAL_IN4_CENTRE=0.3
  THERMAL_BRIDGES=build/la8/long/bridges_wb_r1.json THERMAL_PLACEMENT=build/pl_tap19.json
  THERMAL_POUR_GROUPS="9.95,10.05,2.02,1.38;7.95,15.80,0.02,0.00;11.95,7.55,1.27,-0.12;9.95,10.05,0.27,1.38"
  python3 sim/thermal_timing.py --show placed --zone-h 4.30,4.30 -> P1 5.73, P2f 2.38, P3 4.57, P4 1.23; TJ 1.5 ohm
  104.1 C steady, 120.0 C hot-day bound (limit 125), ok.

### 17.4 Next (Tuesday)
1. **From la10_k2** (17.1): s2's board goes to S4 for the P29 run on its routed TX lanes. Work the gates it fails
   (--in2 52 on Q0/Q2, the return vias, G0_D's via in SH702, dc's +1V2_VCCA/+2V5/+3V3_DLY) and the clusters left on
   every seed, then the next campaign.
2. **The In2 pair over a bridge:** S4's 2D solve of the 0.12/0.15 pair with In3-In6 cut (asked 18:35); if a geometry
   exists, a pair width step over the bridges as bridge_width_step does for 50 ohm lines, then decide BRIDGE_FAST_F.
3. **G1_INJN:** turning R813/R814 cannot keep G1_D/G1_DB on F line pads (17.c2); clusters helper 2's alternative, an F
   escape from R814.1 to a via at (41.35, 57.94) with a GND via near (41.35, 57.04), needs an exact check on la10_p13;
   any change near G1_VT goes to S4's P30 rerun.
4. **DLY_OUT / REF_MON / OUT3_N:** REF_MON's bias column (build/pl_tap20.json, the passives pre-approved) and the
   candidate clu8 entries (build/la10/clu2/clu8_cand.py: not live) to check on la10_p13, then a planned build and a
   first-pass A/B; OUT3_N's escape to the reserved site (49.30, 63.50) needs a GND via spot; DLY_OUT: R152/R153 about
   0.8 mm west (a passive move) opens a via column at x 36.6 onto In5.
5. **L8_COSTS:** no gain (71 against 68), left off.
5a. **+2V5_SMP's dc (1.059 % on pl_tap19, la10_p13):** its trunk R1404.1 -> U1403 lays 7.7 mm on In2/In5 there
   (0 mm on pl_tap18, la10_p10, 0.782 %), although power hops now prefer F/B/In4: find which pass lays it (the log's
   "POWER HOP +2V5_SMP" line), then freeze it into hop_plan8.json or give it an In4 trunk.
6. **The release path** (STACK_8LAYER_PLAN item 14 and §6 step 12): the stack-up written into the .kicad_pcb (none is
   written today, on either stack; mfg/make_release reads gen/board.STACKUP for the fab note), mfg/cost_estimate at 8
   layers (board_info.PCB_LAYERS is 8), the gerbers In1-In6 (launch_check's gerber mode takes In5/In6), mech renders
   (+0.05 mm laminate), the final-copper EM/PI (P29, P30, bank job 3, the circuits; S4), parity_check.

### 17.5 The day's log (kept for the record; superseded by 17.1-17.4)

The owner chose "8 layers (Recommended)" at the C decision point (16.4). This section converts live gen/ to
JLC08161H-7628 (F | GND | In2 sig | GND | In4 supplies | In5 sig | GND | B; docs/STACK_8LAYER_PLAN.md 1.3) and routes
toward 0 nets in pieces. Work dir build/la10/. Backups: build/la10/gen_tools_before_la10.tgz (gen/, launch_check,
pcb_check, sim/pi, thermal, stacks.py, config.h, heater_design.py as of 15:10), build/la10/routes_before_la10.py
(routes.py 040eaba6).

#### 17.1 Running (stop with kill -- -PGID; each PID file holds the process-group id)
- **Campaign la10_k2** (18:37; the real one): build/pl_tap19.json (d7a2b598) + build/frozen_hw_rp12 + live gen/ (routes.py
  b8584f15 = build/la10/routes_k2.py; all md5s build/la10/gen_md5_k2.txt; hop_plan8 b4ff8d6b, clu8 100c9b97), the kept
  settings + COSTASLINK_IN2_COST=1.6, PAIR_ROUTER=pairs, GND_FINAL, SNAP, repair 600 s, seeds 1-3 (build/la10/
  campaign.sh). PGIDs build/campaign/la10_k2/s{1,2,3}/pid (stop: kill -- -$(cat .../pid)); gate waiter
  build/la10/wait_la10_k2.sh (find its PID with ps; cgates.sh per seed; log build/la10/campaign.log). The negotiated
  board is saved at once as <seed>/neg.kicad_pcb (NEG_SNAP); negotiation stops by its own rule.
- la10_k1 stopped (all seeds; s1 at 85 -> 43 after negotiation, neg.kicad_pcb kept for S4).
- Planned builds build/trials/la10_p1 (precision hops on In4, hop dump), la10_p2 (the same with the OUTER fallback for a
  failed In4-first hop, dump build/la10/hop_dump_p2.json), la10_p6 (DRONECHIRP_LAYERS=6, the regression against
  la9c_g18): PGIDs in build/trials/<name>/pid.
- **la10_p13** (18:25; replaces la10_p12, stopped: power hops off In2/In5 on 8 layers, the SMA DRC rules by reference;
  PID file build/la10/gate_when_done_p13.pid for its gates). la10_p12 (queued 18:05 by build/la10/launch.sh behind the load gate, < 24; S4's openEMS has it at ~40): the base
  build, pl_tap19 + rp12 + gen/hop_plan8.json (HOP_PLAN on; frozen from la10_p11's dump) + the MMCX voids and TX2
  neck + the 2 mm feed-pour pieces; routes.py b6bf8852, hop_plan8 b4ff8d6b, clu8 100c9b97. Its gates by
  build/la10/gate_when_done.sh (PID build/la10/gate_when_done_p12.pid) once it has run.
- **Clusters helper 2** (an agent, 18:05; §17.c2): REF_MON's bias passives (pre-approved), G1_INJN under the P30
  condition (it may edit gen/revb_plan.py for that alone), OUT3_N's early escape; base la10_p12.
- **la10_p11** (17:45): the planned build on **build/pl_tap19.json** (the clusters helper's placement, gen/clu8.py) +
  rp12 + all of 17.2 (hop dump build/la10/hop_dump_p11.json: the source of gen/hop_plan8.json); gated against
  la10_p10 by build/la10/gate_when_done.sh (PID build/la10/gate_when_done_p11.pid).
- First-pass A/B **la10_f3 / la10_f4** (18:40; pl_tap18 + rp12, seed 1, FIRST_ONLY, BRIDGE_FAST_F=0, one code snapshot):
  f3 DRONECHIRP_L8_COSTS=1 (In5 as cheap as B for slow nets), f4 without. PGIDs build/trials/la10_f{3,4}/pid.
- **la10_f1 / la10_f2 done: 75 / 71** in pieces (the bridge fast-F rule on / off): the rule is off by default now.
- First-pass A/B **la10_f1 / la10_f2** (17:40; pl_tap18 + rp12, seed 1, FIRST_ONLY; f2 with DRONECHIRP_BRIDGE_FAST_F=0):
  PGIDs build/trials/la10_f{1,2}/pid.
- **Campaign la10_k1** (s2 and s3 stopped at 17:45 to free cores: superseded code and netlist; s1 left for the
  8-layer negotiation baseline) (16:03; pl_tap18 md5 ea2ef338, live gen/ with routes.py f65dffb8 = build/la10/routes_k1.py, all
  md5s in build/la10/gen_md5_k1.txt; build/la10/campaign.sh: the kept settings, repair 600 s, seeds 1-3). PGIDs in
  build/campaign/la10_k1/s{1,2,3}/pid (stop: kill -- -$(cat .../pid)); its gate waiter build/la10/wait_la10_k1.pid
  (cgates.sh per seed; log build/la10/campaign.log).
- Planned build **la10_p10** (17:35; pl_tap18 on build/frozen_hw_rp12; everything in 17.2 incl. Q2_GND as a 0.3/0.15
  via at (Q2.x - 0.33, Q2_N.y + 0.42), the feed pours' own priorities (PLL 5, RF 4, DLY 3) kept 0.75 mm off ground
  vias, PREC_RESERVE over CLU_LINES too, collector_pours as a best-rectangle search off the slots): PGID
  build/trials/la10_p10/pid, gated by build/la10/gate_when_done.sh (PID build/la10/gate_when_done_p10.pid).
  la10_p9 stopped (superseded).
- Planned build **la10_p8** (16:55; pl_tap18; everything below: the 8-layer antipad rule, Q2_GND moved for it, the
  precision hops at the class width with PREC_RESERVE and the in-column In4 feed pours, the Q50x collector pours;
  hop dump build/la10/hop_dump_p8.json): PGID build/trials/la10_p8/pid; its gates by build/la10/gate_when_done.sh
  (PID build/la10/gate_when_done_p8.pid; log build/la10/gates.log). p4 and p7 stopped (superseded).
- **la10_p10 gated (18:05; pl_tap18, rp12):** dc **11/11** (PLL 0.641, RF 0.576, DLY 0.919 %), --return-vias **pass**,
  --gnss-keepout pass, --in2 Q2/Q2_N only (baseline), 0 refused, antipads 0 below floor; pcb_check 7 items, all
  zones_intersect between one rail's own feed pours at one priority (fixed after: each feed pour its own priority, from
  10 up, and the pours in 2 mm pieces, each skipped alone near a ground via, for DLY's margin). Collector pours on all
  four (Q501 100 mm2, Q502 126, Q503 90, Q504 100). **Thermal with those pours** (THERMAL_POUR_GROUPS from
  build/la10/tools/pour_frames.py; 8 layers, wb_r1, width step; pl_tap18 and pl_tap19 alike): P1 5.73, P2f 2.38,
  P3 4.57, P4 1.23; **TJ 1.5 ohm 104.1 C steady, 120.0 C hot-day bound (limit 125), ok**; theta 42.7 / 40.0 / 42.3 /
  41.5 K/W by group; 1.2 ohm 111.5 / 131.1 C (over; option only). build/la10/thermal_tj_pl_tap1{8,9}.txt.
- **la10_p8 gated (17:22):** dc **11/11** (PLL 0.641, RF 0.645, DLY 0.679 %: the class-width hops with the in-column
  feed pours); --return-vias 1 (SQ_N's CLU_GND via beside a feed pour lost its In4 fill); pcb_check 18
  (zones_intersect 16: two rails' feed pours at one priority; an isolated copper, a sliver); Q2_GND's bisector spot
  refused (C126.1, N's F escape); collector pours 1 of 4, and that one on the wrong net (the tab misread): all
  fixed in p10.
- Gated so far (build/la10/gates_<name>/summary.txt): p0 dc 8/11 (PLL 1.003, RF 1.095, DLY 1.623 %); p1 RF 0.529,
  DLY 1.055, PLL not laid; p2 PLL 0.631, RF 0.529, DLY 1.087; p3 (1.2 mm first, widened in the column too) 11/11:
  PLL 0.542, RF 0.627, DLY 0.377 %, but six planned via spots in the column refused; p5 (class width, column kept,
  the antipad rule) PLL 0.641, RF 0.670, DLY 1.088 %; ANTIPAD below floor 3 (Q2_N's In1/In3 0.75 for Q2_GND at
  0.80 mm), GND VIA UNJOINED 3 (Q2, Q2_N, SQ_N), --return-vias 1 (SQ_N: CLU_GND's via refused by a hop).
- The clusters helper (17.c) runs its own builds la10_c*; see 17.c.
- The heater helper, resumed (16:00) on the coordinator's two checks (the BCP56's worst-point Tj, the base drive at hFE
  min 25) and on making the 1.2 ohm strings opt-in, the 1.5 ohm the default again (17.h).

#### 17.2 Done (code; backups in build/la10/)
- **gen/stack.py (new):** the stack in one place. DRONECHIRP_LAYERS, default 8 (JLC08161H-7628), 6 the old stack.
  Router layers 0 F, 1 In2, 2 B, 3 In5 (In3 on 6), 4 In4 (IN4_SIG_COST 5.0 for a signal); planes In1/In3/In6; the
  pours' layers (POUR_ZONE, POUR_DIG: In4); W_IN2_50 0.17, W_IN2_BRIDGE 0.28, PAIR_INNER 0.12/0.15.
- **route_l8tree's logic folded into live gen/** (router, routing, negotiate, bga, board, board_info, routes, antipads,
  gndfinal, stamps): every layer list and cost from stack.py; ANY/OUTER with In4 first for the rails; In3/In6 planes,
  In4/In5 GND fills; the zone's and the digital region's supply pours on In4; launch voids and bridge no-fills on every
  inner layer. DRONECHIRP_LAYERS=6 gives the old lists (checked by import; a 6-layer build A/B is still to run).
- **The In2 rule on 8 layers:** no In3 track keep-out (In3 is a plane); the via ban stands (in2_line_keepout,
  pairs.in2_keep: through items only). in2_routed bans vias round the coupled 0.12 mm legs too.
- **Pairs:** gen/pairs.py per-layer leg widths (geometry(w_layers=)): coupled pairs 0.20/0.15 on F/B and 0.12/0.15 on
  In2/In5 (routes.PAIR_W_LAYERS); revb_plan.W_RF_IN2 = 0.17.
- **Bridges:** fast nets (gnss_fast_nets) cross the slots' bridges on F only (bridge_fast_keepouts, merged into
  zone_keep; DRONECHIRP_BRIDGE_FAST_F=0 off); P29's keep on In4 as on In2/In5; the +2V5_CML spine on In4.
- **Antipads on 8 layers:** the stub layers by the stack; B's reference plane (In6) takes the "_IN4" radii; the ground
  layers In1/In3/In6.
- **Precision rails (HOP_PLAN for In4):** on 8 layers +3V3_PLL/RF/DLY are searched at 1.2 mm first with In4 the cheap
  layer (PREC_COST) and widened to 1.0 mm on In4 in the column too; their dump is to become gen/hop_plan8.json
  (HOP_PLAN's 8-layer file), keyed on pl_tap18.
- **gen/project.py:** 8-layer docstring; "Pairs on the inner layers" (opt 0.12/0.15) and "50 ohm on the inner layers"
  (opt 0.17) rules. The 6-layer DRU is unchanged.
- **tools/launch_check.py (shared):** the board's own stack (its layer table, via sim/em_lib/stacks.for_board). Six
  layers byte-identical (la9_ab6/s1: --in2, --return-vias, --gnss-keepout). Eight: --in2 over In1 and In3 for the 0.17
  lines and 0.12 legs, In1 alone for 0.28 bridge lines; --gnss-keepout's planes In1/In3/In6. Not yet pushed to the pod.
- **sim/thermal.py:** THERMAL_BRIDGE8=measured (an 8-layer board's own bridge fractions); the other modes unchanged
  (regressed). build/la10/tools/: pieces.py and bridge_copper.py for 8 layers.
- **Gate scripts:** build/la10/launch.sh (load-gated planned build), build/la10/gates.sh (DRONECHIRP_LAYERS=8; dc.py from
  Layout agent 9's build/la9/ab/tree8/sim/pi until S4's sim/pi/stack.py is in).

- **Antipads, the 8-layer rule (16:25; the coordinator's, from S4's via models):** antipads.rule8: F-In2 (and F+In2+B,
  B-In5) holed on every layer not joined, In1/In6 included, 0.8 mm (In6 0.9; B-In5's In1 0.9), floor 0.8
  (DRONECHIRP_ANTIPAD8_F2IN2_MIN, pending S4's 0.7 run); F-In5, B-In2, In2-In5 every layer not joined at 0.6 (In2-In5's
  In4 0.7); F-B unholed. gndfinal.hole_of and FAST_VIA_NEED (1.42 mm) follow it.
- **Precision rails, as tuned (la10_p0-p4):** p0 (searched 0.6 mm, In4 0.8): PLL 1.003 %, RF 1.095 %, DLY 1.623 %.
  p1 (In4 first at 1.2 mm, widened 1.0 mm on In4 in the column too): RF 0.529 %, DLY 1.055 %, PLL not laid (fixed: the
  OUTER fallback), but the column's In4 copper took the via spots of VAC_REF0's wall escape, SQ_N's CLU_GND via and
  C503's row vias. Now: the class width first (PREC_W 0), In4-first costs (PREC_COST), widened outside the clock column
  only to PREC_FEED (DLY 1.5, PLL/RF 1.2 mm). The hop dump of the passing build becomes gen/hop_plan8.json
  (build/la10/make_hop_plan8.py) and HOP_PLAN's default on 8 layers.
- **The 6-layer fallback is exact** (la10_p6 = la9c_g18, every segment, via and zone).
- **la10_p0's gates** (8 layers, pl_tap18): 0 refused, branch 0 over, pcb_check 0 (the DRU parses: a planted bad rule
  gives 702 items, ours 0), --in2 Q2/Q2_N only (as on 6 layers), --gnss-keepout and --return-vias pass, dc 8/11.

- **Heater pass devices (the coordinator, 16:45):** B.Cu collector pours approved, planned in gen/ before routing:
  routes.collector_pours (COLL_POUR, default on): about 100 mm2 on each Q501-Q504's tab net from the tab's inner edge
  away from pins 1/3, kept 0.5 mm off every other B pad, clipped to the board, widened to keep the area. 1.5 ohm stays
  the default (DRONECHIRP_HEATER=1r2 an option, not for release). The pass device becomes the BSP295H6327 with
  U501 on +5V_HEAT (the heater helper, round 3, after its checks: SOA, Vth spread, loop PM over temperature, the
  TLV9064's ranges on 5 V); that is a netlist change, so routing will need a new frozen hardware snapshot.

- **From the clusters helper's hand-back (18:00):** ROUTE_PAIRS on 8 layers: DLY_OUT, U104 OUT1/OUT3, REF_MON on
  (0, 2, 3) with PAIR_L8 (In5 as cheap as F; 0.12 mm legs there). _prec_reserve now guards every power hop on 8 layers
  (+2V5_SMP had taken U104-IN1_P's planned via) and PREC_SITES (OUT3_N's exit via at (49.30, 63.50), keyed on U104.16).

- **MMCX voids (S4's model, the coordinator's approval):** gen/rf_launch.MMCX_VOIDS (J1003/J1004/J1401/J106/J1402-
  J1407/J702/J802): no fill within 1.6 mm of the pin on In1-In6 and B, F pour 1.2 mm off (routes.rf_voids); the TX2
  direct ports J1003/J1004: routes.mmcx_necks, a 0.12 mm neck 1.0 mm past the 1.52 mm pad's edge, then 0.29 mm
  (TX2_MMCX_P/N in the RF class for the 0.25 mm CPWG gap).
- **gen/hop_plan8.json** (HOP_PLAN on, 8 layers): the precision hops from la10_p11 (pl_tap19), keyed on R494.2 and
  each hop's end pads; laid, then widened outside the column and fed with In4 pours inside it.

#### 17.3 Next
- la10_p5's gates (the antipad rule, the hops as tuned): --return-vias, dc 11/11; then gen/hop_plan8.json from its dump
  and HOP_PLAN on; post the planned board for S4 (P30 pre-check, dc of the In4 plan).
- la10_k1's boards: re-lay the antipads with the 8-layer rule (build/la10/tools/reantipad.py on a copy) before gating.
- Campaigns from the clusters helper's placement (pl_tap19+, gen/clu8.py) with the frozen hop plan; a first-pass A/B of
  DRONECHIRP_L8_COSTS (In5 as cheap as B for slow nets).
- Release items not yet done: the board's stack-up written into the .kicad_pcb (KiCad's default 8-layer stackup is
  there now; mfg/make_release reads gen/board.STACKUP for the fab note); cost_estimate's 8-layer price
  (board_info.PCB_LAYERS is 8); mech renders (+0.05 mm).

### 17.h Heater helper
(Layout agent 10, heater helper, 2026-11-27 15:10-17:30, STACK_8LAYER_PLAN §3 item 17 and the coordinator's three
follow-ups. Files are in build/la10/heater/; the analysis is docs/THERMAL.md 11-11.3.)
- **Heater strings.** The default is five 1.5 ohm 2512s (FRC2512F1R50TS, the 6.04 k divider, 0.50 A, 2.5 W a group).
  - The 1.2 ohm strings (FRC2512F1R20TS C2960682, 7.5 k, 0.60 A, 3.0 W) are an option, not for release.
  - `DRONECHIRP_HEATER=1r2` selects them in gen/ (with build.py), sim/thermal*.py and heater_design.py.
  - `DRONECHIRP_HEATER=1r2 make [test]` does the same in firmware/: it defines HEATER_STRING_1R2 and builds in
    build_1r2/.
  - heater_design.py writes both strings' gains into one pair of headers. The default's layout file is
    build/thermal_layout_ecp5_cover.json; the 1.2 ohm's is build/thermal_layout_ecp5_cover_1r2.json.
- **The pass device (the coordinator's option C + B), in both settings:**
  - Q501-Q504 are now **BSP295H6327** (Infineon, LCSC C152410, 431 in stock 16:23, $0.66) on the same
    SOT-223-3_TabPin2 footprint (1 G, 2 and the tab D, 3 S).
  - The gate resistors R504/R515/R526/R540 are **220 ohm** (R 220 TF, C478868, already on the BOM), not 100.
    Reason: the phase margin over temperature, 46.9 -> 57.5 deg at the op-amp's typical corner. It is one value in
    gen/sch_heat.py if the coordinator keeps 100.
  - **U501 pin 4 (V+) and its decoupler C514 pin 1 move from +3V3 to +5V_HEAT.**
  - The sense is the approved 0.75 W 1206.
- **Netlist changes for the frozen snapshot.** Refs and footprints are unchanged.
  - Q50n's value and LCSC; R504/R515/R526/R540's value and LCSC.
  - Renamed nets, pins unchanged: Net-(Q50n-B) -> Net-(Q50n-G) and Net-(Q50n-C) -> Net-(Q50n-D), n = 1-4.
  - U501.4 and C514.1 now on +5V_HEAT.
  - **Layout-side names that still say -C or -B:** gen/project.py:91's Heater class pattern "Net-(Q50?-C)" (now
    "Net-(Q50?-D)") and gen/placement.py:2155's 'Net-(Q502-B)' (now 'Net-(Q502-G)').
- **The four checks** (docs/THERMAL.md 11.3):
  - SOA: at the worst point (2.5 V; 0.294 A or 0.357 A) the hot DC limit is 1.48 W or 1.37 W, against 0.735 W or
    0.893 W.
  - Vth: the worst gate is 4.02 V for 0.60 A (3.79 V for 0.50 A). The op-amp gives 4.73 V on the drone (0.06 V spare
    on USB at its 4.10 V floor).
  - Phase margin: at least 50.4 / 57.5 / 63.0 deg at the op-amp's own 45 / 55 / 63 deg (the BCP56 with 100 ohm had
    49.7 / 56.0 / 60.9).
  - TLV9064 on 5 V: every input sits at 0-0.6 V, the output at 0-4.02 V; no 3.3 V-domain node is driven by U501.
- **The standing Tj gate.** It is sim/thermal_passdev.py; thermal_timing.py prints it as TJ lines. The limit is 125 C,
  for both strings, with THERMAL_POUR defaulting to 10 x 10 mm centred on the tab.

  | Stack | String | Steady (C) | Hot-day bound (C) | Verdict |
  |---|---|---:|---:|---|
  | 8 layers | 1.5 ohm | 103.7 | 119.5 | ok |
  | 8 layers | 1.2 ohm | 111.0 | 130.6 | over |
  | 6 layers | 1.5 ohm | 105.0 | 124.6 | ok |
  | 6 layers | 1.2 ohm | 112.5 | 136.4 | over |
  | 8 layers, pads only (as routed) | 1.5 ohm | 163.9 | | over |

  The real pour outline goes into THERMAL_POUR once the planned build lands.
- **Checks:**
  - build.py: ok through harness (ERC 0, pin audit PASS); parity fails on others' shared files only.
  - net_check: 212/212.
  - make test: 10,665 checks, 0 failures, both settings. check-gen is up to date.
  - The ARM build is 32,432 B both ways.
  - The gains are unchanged.

### 17.c Clusters helper (8 layers)
Layout agent 10's clusters helper (from 2026-11-27 about 15:35; logs "(Layout agent 10, clusters helper)"): placement and
planned copper for the clusters that never route, on live gen/ at 8 layers, from build/pl_tap18.json. Work dir
build/la10/clu/ (mkpl.py: the make_pl_tap19+ scripts' shared body, cyck.py's courtyards; netpads.py: a net's or part's
pads on a placement; boxdump.py: a board's copper in a box). Planned copper in gen/clu8.py (ESC / LINES / GND, keyed on
pl_tap19+'s own pads).
- **Running** (stop with kill -- -$(cat build/trials/NAME/pid)):
  - la10_cfb / la10_cfn (17:32): the first-pass A/B pair on one code snapshot (routes.py cb4c1962, clu8 100c9b97;
    build/la10/clu/ab_gen_md5.txt): pl_tap18 against pl_tap19, seed 1, TRIAL_FULL=1 FIRST_ONLY=1 PAIR_ROUTER=pairs
    GND_FINAL=1 SNAP=1. Compare with python3 build/la9/clusters/fpcmp.py build/trials/la10_cfb/log.txt
    build/trials/la10_cfn/log.txt.
- **Placement build/pl_tap19.json** (md5 d7a2b598; build/la10/clu/make_pl_tap19.py from pl_tap18, mkpl.py's courtyard
  check):
  - U1205 (USB CC TVS, owner-approved IC move) (43.20, -70.30) -> (42.00, -70.30), 1.2 mm west;
  - R1204 (41.25, -70.33) -> (39.90, -70.33) and TP1201 (38.60, -70.00) -> (37.60, -70.00) (FT_RESET_N's pull-up and
    test point) to make the room;
  - R431 (+2V5_CML's monitor divider, F over U105) (44.00, 122.31) -> (41.25, 122.56) beside R432, off DLY_IN's
    U105-end via spots.
  - No other IC moved. Thermal on pl_tap19 (gates.sh, width step, wb_r1's bridges): P2f 2.38, P3 4.57, P4 1.23,
    the same as pl_tap18.
- **gen/clu8.py** (md5 100c9b97; every entry keyed on U1205.5 at pl_tap19's spot plus its own parts):
  - ESC: USB_CC2 U1205.5 -> J1201.B5 on F; DLY_IN F escapes at C150.2 / C151.2 to vias (48.90, 73.65) / (48.90, 74.25)
    and B escapes at U105.4 / U105.5 to vias (44.20, 123.25) / (43.60, 123.75), R150.1 and R151.1 (under R150) onto
    them; DLY_VBB round them (pin 6 -> C152.2, C152.2 and R151.2 to vias, R150.2 -> R151.2); U104 OUT1 (pins 12, 11)
    to vias (54.04, 64.45) / (54.04, 65.55) east of +5V_HEAT's B trunk.
  - LINES: DLY_IN_P / DLY_IN_N, In5, 0.12 mm, 50 mm from the clock column to U105; DLY_VBB on In2 between its two
    vias; OUT1_N / OUT1_P In5 stubs north to y 58.6. Every corner is on the router's 0.1 mm grid.
  - GND: six return vias, 0.85-1.0 mm from their fast vias: (49.40, 72.90), (48.90, 75.15), (44.20, 122.35),
    (43.55, 124.65), (54.95, 64.50), (54.04, 66.45).
- **Gates la10_c4** (pl_tap19 + clu8 cfd709ae = 100c9b97 with OUT1's stubs to y 57.5, rp12, 17:00 code; gated
  against la10_p9, which Layout agent 10 says is not a valid base (stopped mid-build): the base is la10_p10, 17:35
  code, whose fixes take out the 16 zones_intersect and SQ_N's return via; a pl_tap19 planned build on that code is
  next once the A/B frees the cores; build/la10/gates_la10_c4/summary.txt):
  - planned refused/conflict 1 (rev B's GNSS chains: the same 1 as la10_p9);
  - pcb_check --placement: 16 items, all zones_intersect, the same 16 as la10_p9 (p9 also has 1128 others);
  - --in2: Q2/Q2_N's 4 (baseline); --gnss-keepout passes; --return-vias 1 (SQ_N's (34.92, 83.10) GND via not on
    In4, Layout agent 9's; p9 has 9);
  - dc 11/11 PASS (PLL 0.641 %, RF 0.644 %, DLY 0.686 %);
  - pieces against p9: DLY_IN_P and DLY_IN_N whole, USB_CC2 4 -> 3 groups (U1205.5 joined to B5); G1_MUX_N 2 -> 3
    (an F stub at (55.75, 55.3-57.25) p9 has; nothing of clu8's within 1.9 mm); the rest (+3V3, MON_RF1/2, U101-FILTB,
    ...) moved with the code between p9 (16:56) and c4 (17:00): p9 has 750 more vias.
  - thermal P2f 2.38 / P3 4.57 / P4 1.23.
- **Item results:**
  - U1205: CC2's pin had no via spot at pl_tap18 (0.385 mm novia ring against USB_DM's A7-B7 jumper clearance); moved
    1.2 mm west, USB_CC1, USB_CC2, MON_CC1/2 and FT_RESET_N whole in the trials (la10_c1, c3).
  - DLY_IN: whole by plan (la10_c4; trials c2 / c3).
  - U104 OUT0 / OUT1: OUT1 escapes laid and routed whole from them in the trials (as single nets); OUT0 left to the
    coupled pass (la10_c0 laid it coupled on F/B on pl_tap18). With all four planned, no GND via spot met 0.85-1.0 mm.
  - R520-Pad2: no change needed; joined on 8 layers by the router (la10_c0's sequential pass, heat ok).
  - G1_INJN: not done. revb_plan's G1_D / G1_DB runs land on R813.2 / R814.2 at a fixed x (D pin - 1.94 mm); turned
    180 degrees, those pads become G1_INJP / G1_INJN, so the P30 VT plan cannot stay as it is. For the P30 rerun:
    needs a revb_plan change (G1_D / G1_DB landing on the turned parts' west pads) before the turn.
  - Item 5: U201-CLK and DCLK_DECLR route on 8 layers (la10_c0 sequential pass). Still open: DLY_OUT, REF_MON, OUT3_N,
    U104-IN1_P (below).
- **Left, with the mechanism:**
  - DLY_OUT: walled at both ends. The U105 west pins are 1.16 mm from R152 / R153 (no via spot between). C130 / C131
    sit over +2V5_SMP's 1.5 mm In5 trunk (x 45.9-47.4). DLY_IN takes the only clean In5 column (x 46.7-47.5). On In2,
    0.12 mm legs would fail --in2 (vias within 0.42 mm).
    Proposal: DLY_OUT (and OUT1 / OUT3 / REF_MON) in ROUTE_PAIRS with In5 on 8 layers (layers (0, 2, 3), In5 cheap,
    PAIR_W_LAYERS' 0.12 mm), so the coupled pass finds the jogging path.
  - REF_MON: R1420 / R1422 (bias network) sit south of a power band on B / In2 / In5 (y -9.5 to -11.2, x 46-56).
    The FPGA escape vias are at (51.1, -14.1 / -13.3), north of the band, and the other end is 100 mm south (C1425 /
    C1426, y 85). Proposal: move R1420 / R1422 / R1423 / R1424 north of the band beside the escape vias, and give the
    pair In5 in ROUTE_PAIRS.
  - U104-IN1_P: Layout agent 9's CLU_ESC via (45.70, 65.10) is refused because +2V5_SMP's 8-layer via stands there.
    The precision-rail reservation does not cover +2V5_SMP. No other via spot exists within 4 mm of pin 3, and no F
    room for R121. Proposal: reserve that site for +2V5_SMP's hop too. The net does route round in the trial (19
    items).
  - OUT3_N (U104.16) and REFBUF_SEL (U104.2) are walled in the trials after the single-net order. Not yet planned.

### 17.c2 Clusters helper 2
Layout agent 10's second clusters helper (2026-11-27, 18:05-18:45; logs "(Layout agent 10, clusters helper 2)").
Stopped early at the coordinator's pause, before any of its builds landed. Work dir build/la10/clu2/.
**Live gen/ is untouched:** gen/clu8.py is still 100c9b97 and gen/revb_plan.py still a17ab315 (backups
build/la10/clu2/clu8_before.py and revb_plan_before.py). Nothing of this helper's is in any running build.
- **Builds started and stopped** (both stopped at 18:45 by their PID files, before writing a board; nothing of theirs is
  running):
  - la10_d0: planned trial on pl_tap19 with the five clusters' nets (DRONECHIRP_TRIAL=REF_MON_P/N, OUT3_P/N,
    G1_INJP/N, DLY_OUT_P/N, U104-IN1_P, REFBUF_SEL; TRIAL_PAIRS REF_MON_P, OUT3_P, DLY_OUT_P, G1_INJP). Its log reached
    the planned copper: the 6 CLU_LINES and 8 CLU_GND laid, U104-IN1_P's wall escape via (45.70, 65.10) laid (p13 too).
  - la10_dfa: first pass (FIRST_ONLY, PAIR_ROUTER=pairs, GND_FINAL, SNAP, seed 1) on build/pl_tap20.json with live
    clu8 100c9b97. gen/ md5s at its start: build/la10/clu2/gen_md5_dfa.txt (routes.py c471358b).
- **Files (md5, first 8):**
  - build/pl_tap20.json 54e231d7 = pl_tap19 + REF_MON's five bias passives, made by build/la10/clu2/make_pl_tap20.py
    (712e0c87; the first helper's mkpl.py; courtyards clear by cyck). **Not built or gated yet.**
  - build/la10/clu2/clu8_cand.py 04e264d6: a **candidate** clu8 (live 100c9b97 plus REF_MON's entries below). It
    imports cleanly but has not been checked against a board. Copy it to gen/clu8.py only after checking it:
    `CLU8=build/la10/clu2/clu8_cand.py DRONECHIRP_HW_FROZEN=build/frozen_hw_rp12 python3 build/la10/clu2/plchk2.py CU.json build/pl_tap20.json`.
    CU.json comes from build/la10/clu/cudump.py on a pl_tap19/20 board on the current code (la10_p13's).
  - Tools: plchk2.py fc3ece37 (plchk.py with CLU8=), spots.py 8847ef45 (exact via spots for any net, KiCad python),
    near.py 94f71943 (pads within R of a point).
- **REF_MON: placement done (pl_tap20), planned copper drafted, not routed or gated.**
  - Mechanism: in pl_tap19, R1420 / R1422 (49.9 ohm terminations), R1423 / R1424 (20 k / 10 k bias) and C1427 (100 nF)
    stand in a row on B at y -8.4. That is south of the band (the BGA's In2/In5 rail escapes to x 50.5, +1V2_HRX on B
    from x 52.3). L20/M20's escape vias are at (51.10, -14.10 / -13.30), north of the band. exit_stacks lays them
    before any other copper.
  - Effect: la10_k1 s1's pair ran down to the resistors and back up round the FPGA's east side: 198.6 mm for 100 mm,
    with 2 ground vias with no spot.
  - pl_tap20: all five move to one bottom column between the BGA's B keep-out (x 48.9) and the via column, x centre
    49.905, horizontal. North to south: R1424 at y -18.10 (rot 0), R1423 at -16.85 (180), C1427 at -15.60 (0), R1420 at
    -14.35 (180), R1422 at -13.10 (180).
  - Every REFMON_BIAS pad is on the west (x 49.395; C1427.1 49.425). R1420.1 (P) and R1422.1 (N) are at x 50.415,
    0.7 mm west of their vias.
  - B in x 48.9-54.5, y -19.5 to -10.5 had no parts. The courtyards are clear of the keep-out (48.93).
  - clu8_cand's entries (keyed _REF: _PL19, R1420.1 / R1422.1 at their pl_tap20 spots, L20):
    - B stubs R1420.1 -> (51.10, -14.10) and R1422.1 -> (51.10, -13.30): 45 degrees then east, 0.15 mm. Laid before the
      power stages onto exit_stacks' vias.
    - REFMON_BIAS straight down x 49.395 from R1424.1 to R1422.2.
    - One CLU_GND at (52.00, -13.70): 0.985 mm from each escape via, 0.6 from exit_stacks' PPS_GPSDO via (51.40, -13.70).
  - The pair then has to leave the vias south. On B, SPARE3_1's (51.10, -12.50) and BUCK5_PG's (52.00, -12.90) exit
    vias block it, so it should take In5 east between the via rows (0.19 mm clear at 0.12 mm legs), then south at
    x 52.5-53.5. In5 there was free in la10_p11 except +1V2_HRX's hop (In5, y -10.5 to -10.8, x 50.8-53.1) and
    +1V2_VCCA's (In5, x 53, y -9.5 to -6.8).
  - Since 18:25 the hops keep off In2/In5. In la10_d0's log both were re-laid: "+1V2_HRX ... 5.5 mm inner",
    "+1V2_VCCA ... 1.9 mm inner" (In4, unless the all-layers last resort took them: to see on the board).
  - Next:
    1. Check the In5 way south on la10_p13's board.
    2. Plchk the candidate.
    3. If it is clean, copy it to gen/clu8.py and run a planned build on pl_tap20; gate it against la10_p13.
    4. Run a first pass (with an A/B on pl_tap19) for the pair.
  - Optional: planned In5 LINES from the vias past the band, as DLY_IN's.
- **G1_INJN: not done; turning R813/R814 fails the owner's condition. revb_plan.py is not edited. Nothing is flagged
  for the P30 rerun.**
  - Why the turn fails: the 0402 pads are 0.54 x 0.64. R819 (y 57.35), R813 (58.30), R814 (59.26) and R1407 (60.21)
    stand 0.31-0.32 mm apart pad to pad.
  - Turned 180 degrees, G1_D lands on R813's west pad (42.584, 58.30) and G1_DB on R814's west pad (42.584, 59.26). The
    INJ pads then face U810.
  - G1_D (W_RF 0.29) must reach both R819.1 / R813.2 and pin 2 along its axis. G1_DB (0.20) must reach pin 3. Neither
    can pass between the stacked pads: 0.32 mm, where even 0.1 mm needs 0.42.
  - Going round the stack makes a branch over 2 mm, which the branch rule bars. The VT helper removed the 0.9 mm
    branches for this reason. The other way round is a via onto In2, which P30's "no In2 here" bars.
  - So the turn cannot keep G1_D/G1_DB on F as line pads, even with G1_VT itself untouched.
  - Proposal, no turn and no revb_plan change: a clu8 ESC from R814.1 on F, 0.15 mm:
    1. west along y 59.26 to (41.35, 59.26);
    2. north along x 41.35, 0.20 mm off CLK_S0_N's via (40.85, 58.65) and 0.28 off G1_INJP's via (41.934, 57.925);
    3. to a 0.3 mm via at (41.35, 57.94), held 0.39 mm from R1406.1's B pad for the novia ring.
  - Checked by hand on la10_p11 only: the In4 +2V5_SMP trunk is 0.76 mm off, and Q2's In2 corner is beyond 1.2 mm.
  - Still needs an exact spot check on la10_p13: the GND vias near (41.25, 57.35), and a GND via 0.85-1.0 mm out,
    0.85 or more from the G1_INJP and CLK_S0_N vias (north, about (41.35, 57.04), to check).
  - G1_INJ's ROUTE_PAIRS layers are F/B, so the via joins F-B (unholed).
- **OUT3_N: not done; drafted only.**
  - In la10_p11 and the frozen hop plan, +3V3_RF's U104 hop via stands at (49.20, 62.60), with In5 to (48.60, 63.10) /
    x 48.60 south. PREC_SITES' site (49.30, 63.50) is free.
  - Draft ESC: U104.16 -> (49.25, 63.55) -> via (49.30, 63.50), 0.15 mm, key _OUT3. On paper it is 0.225 mm from
    OUT3_P's F stub (x 49.75) and 0.54 from pin 16's pad edge.
  - The GND via 0.85-1.0 mm out is the hard part:
    - U1405 (B) has pads at x 48.438, y 63.0-64.5.
    - C1436.2 is at (50.09, 63.0) on B, and R123.2 / OUT2_N's stub on F at x 50.25-50.49.
    - The (49.2, 62.6) hop via.
    - Needs an exact search (spots.py GND 49.30 63.50 0.85 1.0) on la10_p13.
  - The first helper's (49.35, 62.94) ends 0.07 mm from that hop via: not usable now.
- **Item 4:**
  - U104-IN1_P: its planned via (45.70, 65.10) is laid on the 18:25 code (la10_p13 / la10_d0 logs: "WALL ESCAPE
    U104.3 ... end (45.70, 65.10)"); whether the net then routes whole is untested.
  - DLY_OUT: the pins (B, x 37.56) and R152/R153 (x 36.40) leave 0.47 mm. P (pin 20, y 123.75) cannot pass N's
    pin-21-to-R152.1 line on B. So one leg needs a via, and there is none between them.
  - A candidate via for N at (36.4, 122.4) is 0.195 mm from +3V3_DLY's via (36.85, 122.75) on la10_p11. P has no
    nearby spot (DLY_FTUNE's line at y 125.25).
  - Proposal, a passive move: R152/R153 about 0.8 mm west, to open a via column at x 36.6 for both legs (In5, free
    here). The terminations then become bottom stubs. Check on la10_p13 first (+2V5_SMP's In5 trunk under C130/C131
    is to be re-laid off In5).

## 18. Layout agent 11 (2026-12-01, from 16:40; updated as results land)

**Read with:** docs/HANDOFF_AUDIT.md (every open item of §1 to §17, checked against the code and la10_k2/s2),
~/pcbs/DroneChirp-TXR/docs/review/DECISIONS.md (the coordinator's decisions on two strategy reviews; STRATEGY_B.md
findings B1-B4, B8, B9, B12, B14, B15 and its "4. Routing" order), and CLAUDE_CODE_CHAT.md's "Layout agent 11"
bullets. Work dir build/la11/.

### 18.0 The method changed on 2026-12-01 (the coordinator, after the reviews): read this first

No floorplan re-order, no size change, 8 layers stay. **No more whole-board campaigns** until steps 1-3 are in
(la11_b0 finishes as the baseline). The router was not the bottleneck; what it was asked to do was.

1. **Placement changes, then freeze it** in a tracked file with its make script:
   - U1407 (the ADS7128) and the Vtune follower (U1406, a TLV9001, with R1434, C1439, C1441, C1443) out from under
     the fan-outs to the pockets at x 0-28 / 52-80, y 112-140, each move trialled alone on planned copper. **The
     ADL5904 detectors stay** (U1405 under the fan-outs, U1404 at (38.2, 88.8)): a 50-70 mm line after a 220 ohm
     tap at 5 GHz is worse than the congestion. A detector moves only to a spot within about 10 mm whose tap line
     gets no longer; show the coordinator the numbers.
   - the new parts of netlist **rp13** (Schematic agent 2 makes it; it owns gen/sch_*.py, gen/schematic.py and
     gen/symbols.py from now on: send it netlist needs, don't edit those): a 16-bit I2C converter in the zone for the
     two level detectors with Kelvin taps of +2V5_CML at the flip-flops, the P28 tap switches on +3V3_RF, two unfitted
     bypass links round the LTC6957-1, a watchdog on PROGRAMN and a pMCU boot strap at the FPGA, the MMCX production
     DNP group;
   - heater or level-part moves the thermal agent T1 asks for (it adds a level path to the thermal gate and re-ranks
     the heater layout once);
   - two or three lacing holes at the north edge, three bottom fiducials, a copper layer-number ladder, the stack-up
     table in the board file (B12).
2. **In4 in the zone as a hand-drawn split plane:** one polygon a rail over its loads, the feeds across the centre
   bridge as planned pours, a via at every supply pin beside its capacitor. **Every rail and GND off the router's net
   list.** dc.py and cavity pass on the planned board before any routing. (The long-nets and rails helper builds the
   mechanism on pl_tap19; the polygons are drawn once on the frozen placement.)
3. **Planned lanes, laid first:** DLY_IN/OUT, RX2, REF_MON and U104's outputs as coupled 0.12 / 0.15 striplines on
   In2/In5 in reserved lanes; lanes on In5 (and In2) under the bank columns for the long slow nets (PMCU_NRST/SCL/SDA,
   PPS_GPSDO and the like), a slot on a bridge for each net that crosses. Then the lane match within 5 ps.
4. **The router: local nets only,** negotiated, on the frozen placement.
5. **Stragglers by rip-and-rework on the frozen board,** 15 nets or fewer a step, each step in a tracked recipe (the
   pod's RC2 recipe; this board has no such tool yet: to port into tools/).
6. **After closure:** grow every 0.30/0.15 via to 0.45/0.25 where the copper allows (B14); list the 0.12 mm land pairs
   under the BGA for the order notes (B15).
7. **Only if ten or more nets remain:** the +6 mm at y 60 option goes to the coordinator with its numbers.

Standing decisions from the same day: hardware/ gets the best 8-layer board at the next routed result, marked work in
progress in docs/LAYOUT.md and the README; pairs cross the slot bridges on In2 at 0.12 / 0.15 with no width step (S5:
105.9 ohm) and BRIDGE_FAST_F stays off; the fork review X4 is redone once just before release; the JLCPCB cart is
with the owner.

### 18.1 Running (stop with kill -- -PGID; each PID file holds the process-group id)
- **Campaign la11_b0** (16:56): baseline seeds 4 5 6 on build/pl_tap19.json + build/frozen_hw_rp12, the kept
  settings, stamps on. Code: build/campaign/la11_b0/tree (= la10_k2's code). PGIDs in
  build/campaign/la11_b0/s{4,5,6}/pid; the gate waiter's in build/campaign/la11_b0/wait.pid (tools/route_gates.sh on
  each seed as it ends; campaign.log there). Slow: the machine's load was 30-75 from other jobs.
- **Gates helper** (an agent, from 16:57; §18.g; tree build/la11/gates/tree, builds la11g_*): the causes of --in2's 52
  and the planned board's 4, G0_D's tunnel via in SH702, the 10 antipads below the floor; then the via-pair and
  ground-via rule for planned lanes, B14's via-growing pass, the In1-under-F check as a launch_check option.
- **Long-nets and rails helper** (an agent, from 16:58; §18.l; tree build/la11/long/tree, builds la11l_*):
  redirected at 17:15 to step 2's mechanism (the In4 plan table, supply-pin vias, sense lines, rails and GND off the
  router's list, the planned-board gate).

### 18.2 Done
- **The audit:** docs/HANDOFF_AUDIT.md, 172 rows; the coordinator's answers are in its 0.1b.
- **tools/doc_check.py runs again** (it crashed on ALERT_N since rp10): 58 claims, 307 matches, 0 stale.
- **The campaign and gate scripts are in tools/** (15.3, B9): tools/route_campaign8.sh TAG PLACEMENT SEEDS (the kept
  settings, load-gated, a gate waiter; the seeds run from a frozen tree build/campaign/TAG/tree), tools/route_gates.sh
  SEED_DIR, tools/route_tree.sh DIR (a frozen tree: copies of gen/, tools/ and sim/'s code, links to the rest), and the
  la8/la9/la10 tools as tools/route_*.py. **Never run a campaign from live gen/ while editing it** (a build imports
  negotiate, pairs, gndfinal, antipads, tune, silk and tidy late, and its refill is a fresh process). **And sim/ is
  shared:** at 17:00-17:25 the pod's board-frame files were pushed here mid-campaign, and every tree made before
  that needed tools/board_frame.py linked in (done for la11_b0's, the helpers told).
- **The lane match is a gate:** sim/pair_skew.py has a "lane match" row (LANES: each lane's data delay less its clock
  delay at its flip-flop, lane to lane, 5 ps), gated on this board, reported on the pod; pushed to the pod (its pairs
  and failed lists unchanged). la10_k2/s2: 73.8 ps [70.2, 77.1]. The budget the coordinator accepted: UI 200 ps, less
  the NB7V52M's 40 ps setup and 50 ps hold, the 5 ps of copper, the 10 ps delay step and the ADCLK944's 15 ps output
  skew, leaves 80 ps for the DCU's sub-UI lane skew and drift. An integer-UI offset between lanes after reset is the
  gateware's pattern alignment, not an eye matter (to note for the gateware agent).

### 18.3 Next, and where each piece of mine stands (17:50)

**My dev tree: build/la11/lane/tree** (tools/route_tree.sh). Nothing of it is in live gen/ yet; live gen/ is still
la10_k2's code. Its changes, each to fold in with the helpers' diffs:
- **gen/tune.py: the lane match.** lane_match(board) after pair_skew's lane row: coupled trombones on the early lane's
  data pair (_coupled_runs finds its straight coupled runs on an outer layer; _stretch lays trombones TROM_D 1.2 mm
  wide, mitred, each leg gaining exactly 2h; DRONECHIRP_LANE_MATCH, _LANE_TARGET 1.5 ps, _TROM_HMAX 10 mm), equal
  bumps only if no trombone fits. **Proved on a copy of la10_k2/s2** (build/la11/lane/t2, test_lane.py): two
  trombones on TX0's 15.4 mm run at placement (8.7-24.3, 9.8), 5.46 and 1.13 mm deep; lane match 73.8 -> 1.1 ps
  [0.7, 2.7]; TX0's own skew unchanged at +0.9 ps (both legs +12.47 mm); no other row moved; DRC as before (2 + 74);
  --gnss-keepout as before. pair_skew times the added copper at the coupled figure (5.83 ps/mm). **Not yet called by
  gen/board.py's refill_only** (add: tune.lane_match(board) before tune.match(board), then match again).
- **gen/pairs.py: route_coupled(corridor=)** and corridor_keep: the centreline confined to per-layer boxes.
- **gen/routes.py: planned_lanes(R, pads)** from gen/lanes.json, called after launch_keepout and before the power
  stage (needs DRONECHIRP_PAIR_ROUTER=pairs). Pairs by the coupled router in their corridor, single nets by
  route_net(corridor=) with squares round their own pads; what is laid becomes fixed copper; "LANE REFUSED" lines.
  gen/lanes.json there is a trial table (TX0, TX1). First trial: build/trials/la11_lane1 (running).
- **gen/revb_plan.py:** vt_plan0b accepts C1440 / C1444 gone from the area (they leave with U1406 / U1407; the lane-0
  VT plan was keyed on them and fell back to an older variant, 6 planned segments refused, in trial la11_adc_w1).
- **gen/board_info.py, gen/board.py: the sheet.** SHEET (a 140 x 305 mm User page, origin (30, 97), the rule "hug"),
  the title block, set_sheet_paper() after each save of a new board, same_sheet() before a refill. Boards built from
  this tree are in the new frame; every shared tool and tools/route_*.py asks the file where its board sits
  (tools/board_frame.py), so old and new boards both read right.

**Placement (step 1):**
- **tools/make_placement.py** (tracked) with **hardware/placement_base.json** (= build/pl_tap19.json, md5 d7a2b598):
  the base, then STEPS in order, writing hardware/placement.json; --steps FILE.json --out FILE for a trial;
  --spot for clash-free spots; courtyards from build/courtyards.json (tools/route_courtyards.py BOARD). STEPS is
  empty until the freeze.
- **The ADC move, trial 1** (build/la11/steps_adc_w1.json -> build/la11/pl_adc_w1.json; planned build
  build/trials/la11_adc_w1): U1407 to (19.66, 121.10) B with U1406, R1434, C1439-C1444 and TP1401-TP1403 beside
  it, the west pocket's bottom side by U203. The pockets are laced with the banks' ground-via fields (14 planned GND
  vias under the group at (19.5, 113.5)); this spot has none. **It will move again:** T1's preliminary heater list
  puts R531 at (28.0, 116.5) and R529 at (17.5, 127.5), both on it.
- **Waiting on:** T1's final heater and loop-sensor moves with tolerances (preliminary list in the chat log, 17:45);
  Schematic agent 2's rp13 (U412 ADS112C04 WQFN-16 beside U203 with its filters and two 16.9 k Kelvin taps at
  U201 / U301 pin 12; U1004 MAX6369 watchdog at the FPGA's SW corner, WDT_KICK on V1; PMCU_BOOT0 on P20; U712 / U812
  onto +3V3_RF; two DNP links at U101; the MMCX DNP field).
- **Then:** B12's bottom fiducials, layer ladder and stack-up table, two or three lacing holes at the north edge; the
  freeze into hardware/placement.json; a message to the coordinator.

**Lanes (step 3), the facts gathered so far:**
- 41 nets have pads on both sides of the cold slot: 11 rails; 9 pairs (TX0, TX1, G0_MUX, G1_MUX, U104 OUT0 / OUT1 /
  OUT3, REF_MON, RX2); 12 slow nets (GNSS_EN, D402-A, D403-A, PMCU_NRST / SCL / SDA, PPS_F9P, PPS_GPSDO, RX_SEL,
  SNS_SCL / SDA, TX_EN), 13 with rp13's PMCU_BOOT0.
- The coordinator: TX0 on the x 11-18 lane bridge, TX1 on x 62-69, referenced to In1. On la10_k2/s2 both ran down the
  1.5 mm edge rails (TX0 at x 0.5-0.9), because P29 shuts F within 5 mm of J701 (7, 32) and 3 mm of the input line
  (J701 -> C701 (13.3, 32) -> the can's tunnel at (19.7, 33.65)). A lane down x 11.3-17.7 must be on In2 from about
  y 28.5 to 37 (the crossing, at 90 degrees, its vias outside the cans SH701 / SH702 at x 20.5-35.5 and 8.7 mm from
  the jack) and may stay there to the DC blocks C202 / C201 at (14.2 / 16.3, 52.5). Lane 1's jack J801 is at
  (73, 47.5), so TX1's crossing is at y 44.5-50.5, 2 mm from its DC blocks at y 52.5: the tight spot.
- The RX lanes' muxes stand at x 41 (U711) and x 54 (U811), so G0_MUX / G1_MUX cross on the centre bridge, not the
  lane bridges.
- The long-nets helper measured the bridges on s2 (its 18.l): the centre bridge has In2 free at x 30-34 and 45-50, F
  at x 32-39 and 40.5-45; the x 11-18 bridge carried 9 F tracks and the x 62-69 bridge +2V8_GNSS and +3V3 at 1.5 mm.

**Lanes, results and rulings (18:10-18:20):**
- **TX0 and TX1 are laid by plan** (trial build/trials/la11_lane2, gen/lanes.json v2 in my tree): TX0 65.6 mm (87.3
  before), F to a via pair at (16.85 / 17.65, 22.8) in the cold end, In2 across the x 11-18 bridge and the input line,
  a via pair at (14.9 / 15.7, 50.7), F to C202 / C201; TX1 72.9 mm (106.7 before) on the x 62-69 bridge. Ground vias
  beside every via pair, none without a spot. Table v3 (build/la11/lanes/v3.json) moves TX0's crossing to x 16.0-16.6
  (1.0 mm inside In1's edge) and adds the centre column's eight pairs with one wide corridor on In2 and In5.
- **The lane server** (DRONECHIRP_LANES_SERVER=<dir> on a planned build; mine: build/trials/la11_lanesrv on
  build/la11/pl_c1.json, dir build/la11/lanesrv): it parks before the lane pass; drop NAME.json (a lane table) into
  the dir and NAME.log appears in seconds with each lane's line and every laid item ("LANE ITEM"); `touch stop` ends
  it (or kill -- -$(cat build/trials/la11_lanesrv/pid)).
- **The coordinator's rulings:** lane 1's GNSS input line is not re-planned (P30-verified copper); TX1 stays as laid
  and S5 judges P29 on the planned copper, both lanes at L1 and L5 (if lane 1's margin is under 10 dB, move TX1's In2
  run east within the bridge first). Ask S5 for the 2D solve of TX0's pair with In1's edge 1.0 mm off; widen In1 on
  that bridge by 1 mm only if S5 asks and T1 allows (asked). The crossing-window rule is approved and written into
  SIMULATION_PLAN.md §5's P29 text (pushed to the pod, 18:15). The thermistors stand 1.16 mm off the flip-flops'
  centres (T1 asked for the tracking error). The sheet, fiducials, ladder, stack-up block and lacing holes go live
  with the freeze.
- **Ten pairs laid, none refused (18:22):** table build/la11/lanes/v5.json (= my tree's gen/lanes.json). Order: TX0,
  TX1, G0_MUX, G1_MUX, RX2 (In5 dear for these three: each 5 Gb/s lane has two vias a leg), then U104 OUT3, OUT1,
  OUT0, REF_MON, DLY_OUT (the clocks take the crossings; REF_MON four via pairs). With OUT1 third, three lanes were
  refused: keep this order. Full planned build with them: build/trials/la11_pl5 (gate it with
  tools/route_gates_planned.sh la11_pl5 build/la11/pl_c1.json). Seven slow cross-slot nets as single-net lanes
  (v6.json) all failed on a bug in the end squares (pads.of, not pads.net; fixed in my tree, lane server restarted).
- **Rules to build in and gate** (the coordinator, 18:25; the rules auditor's tools/rules_check.py when it lands): a
  ground via within 1 mm of every fast via; four ground vias under every exposed pad that can take them (not U201 /
  U301: one centre via, thermistors beside it); no via hole in a component pad (BGA lands and exposed pads excepted);
  decoupling within the P26 distance of every IC supply pin; power and ground vias at class size, two per layer
  change; a ground via within 1.5 mm of every ground pad. **The freeze waits for the auditor's first list and rp14.**
- **To send S5** (agent "ae99ac33844bfdc63") when the centre pairs are in: a planned board with TX0, TX1 and the GNSS
  chains, for P29 on both lanes at L1 and L5 and the TX0 bridge-edge solve.
- **Netlist:** build/frozen_hw_rp13 (22 new parts; 19 placed by rule, build/la11/steps_rp13.json, U412's block to be
  redone). **rp14 is coming:** one converter a side at its flip-flop (U412 by U201, U413 by U301), thermistors TH201 /
  TH301 as floating pairs, U513's address strap moved to free an address.

**Then:** fold in (the helpers' diffs are against live gen/ as of 16:56) with the kept settings as defaults; step 4's
one router run on local nets; step 5's rework tool, to port from the pod's gen/rework.py (`gen/board.py --rework SRC
--rip NETS`: the plan rebuilt, SRC's router copper put back item for item but for the nets named, the rest routed) with
its hooks in routes.plan_and_route and autoroute.

### 18.g Gates helper
(Layout agent 11's helper for the release gates on build/campaign/la10_k2/s2, 2026-12-01 16:57-18:45. Tree
build/la11/gates/tree (gen/ and tools/ frozen, tools/ re-synced with live at 17:35 for the board-frame push); scripts,
logs and outputs build/la11/gates/. **Nothing of mine is running**; the parked pair server was stopped by its stop file.)

**READY TO FOLD (18:45).** Diffs against live gen/ and tools/ (each verified with `patch` to reproduce the tree's file;
your 18:06 copies are superseded, re-take them):
`build/la11/gates/tune.diff`, `antipads.diff`, `pairs.diff`, `routes.diff`, `routing.diff`; new files
`build/la11/gates/fastvia.py` (-> gen/fastvia.py) and `route_grow_vias.py` (-> tools/); for the shared checker two
independent hunks against the live (board-frame) file, `launch_check_outer_ref.diff` and `launch_check_bridge.diff`
(`launch_check.diff` is both). routes.diff also carries a dev hook in `_pair_server` ("patch"/"after" keys of a
request); drop or keep.

**What to call from planned_lanes:**
- `route_coupled(..., in2=True)` for every lane whose layers include In2 (the rule acts on router layer 1 only; In5 is
  not checked by --in2, so it changes nothing there). On 8 layers in2=True now means pairs._in2_keep8: the centre and
  the fan-outs keep each leg 0.765 mm from another net's 0.45/0.25 via, 0.715 from a 0.30/0.15, 1.29 from another
  holed fast via; if no centreline keeps it, it is laid with the rule as a cost and the log says
  "IN2 RULE SHORT over n mm" (before: laid with no rule and no word).
- Keep `routes.pair_gnd_vias(R, (P, N))` after each pair: it is fastvia's rule now (`gnd_site_sized`: 0.45/0.25
  first, 0.30/0.15 only where that has no site; never in a component pad; outside every holed via's holes).
  `fastvia.gnd_sites(p, n, direction, layers, free=, fast=, legs=)` is for a via pair whose two centres a table fixes
  before anything is laid; it returns `([(x, y, (pad, drill)), ...], why)`.
- Lay the lanes before any ground via is fanned out (you do): routes.FAST_HALO then keeps every later ground via
  (Router.fanout's, anything through routes._via_free, the plan's own) 0.85 mm or more from a holed via.
- `tune._p30_tunnel_run(board, track, layer_name=None)` -> bool; `tune._p30_clear(board, a, b, width)` (VECTOR2I ends,
  width nm) -> bool is the flank test (1.0 mm round a tunnel's segment): call both from `_stretch`.

**The rule** (gen/fastvia.py's docstring has the figures and where each comes from; `python3 gen/fastvia.py` prints
them and self-tests). For an F-In2 or B-In5 via pair: two 0.45/0.25 vias 0.5-0.84 mm apart across the centreline;
holes 0.80 on every layer not joined (0.90 on the far reference plane), floors 0.70 (0.80); a ground via 0.85-1.00 mm
from the via it serves and 0.85 or more from its partner and every other holed via (0.95-1.00 keeps every hole at
target; S4's models have one 0.45/0.25 ground via at 0.95); **no other ground via nearer than 0.85**; other nets' vias
0.765 / 0.715 mm from a 0.12 mm leg's centre (0.94 / 0.89 from a 0.17 mm line); the via itself 1.14 / 1.42 / 1.73 mm
from another fast or RF net's 0.12 / 0.20 / 0.29 mm F track. F-In5, B-In2: holes 0.60, ground via 0.65-1.00; In2-In5:
0.75-1.00; F-B: none, 0.75-1.00 (tried at 0.90). The gate takes as the pair's own: vias of the leg's net and its P/N
partner within pad/2 + 0.25, ANTIPAD zones of the two within hole + 0.05.

**Item 1, --in2 (52 on s2, 4 planned): the gate is right; three causes, all traced point by point**
(diag/in2_points.py -> diag/in2_points_s2.txt: 137 points on In1, the same 137 on In3):
- Q0/Q0_N, 44 points a layer: four planned ground vias 0.61-0.80 mm from the pair's F-In2 vias at U103 (pad
  fan-outs and the placement JSON's 6-layer return via), unjoined, the plane 0.33 mm off their drills. Fixed by
  FAST_HALO (routes.gnd_halo_ok). **Run:** planned build la11g_p1: the nearest ground vias are now 0.86-0.94 mm from
  the two sites (were 0.61-0.80), 0 refused, DRC 0, antipads below floor 0.
- CLK_SM and Q2, 93 points a layer: thirteen other-net vias 0.42-0.63 mm from a leg, all standing before the coupled
  pass (checked in the parked build: 12 planned, 1 local net's). pairs.in2_keep was sized for 6 layers (1.33 mm from a
  via's centre), found no way, and the pair was laid with no rule. **Run** (pair-server trials on a parked seed-2
  build, psrv/t0_old.log against t2_fan.log): leg/via pairs inside the reach CLK_SM 14 -> 0, Q0 0 -> 0, Q2 10 -> 3;
  all three pairs "(In2 rule)"; 16 of 26 pairs coupled as before; ground vias no worse (t4_gnd.log).
- **Left: the planned Q2 start and CLK_SM's via pair at U1401 (revb_plan.clocks / clock_vias), drawn for 6 layers.**
  Q2's 0.17 mm In2 lines pass 0.53 mm from U1401.8's +2V5_SMP via (needs 0.94) and 0.63 / 1.13 mm from CLK_SM's two
  F-In2 vias (1.36 at the floor); the gap between those vias is 1.66 mm and even a 0.12 / 0.15 pair needs 1.80. And
  CLK_SM_P's via at placement (44.01, 62.25) has no ground-via spot at all (tools/route_via_spots.py on la11g_p1: 0
  spots at either size; N's has 709; Q0's and Q0_N's 2,133 / 1,234 at 0.45/0.25). The planned board's 4 failures stay
  until that corner is redrawn as a lane (Q0, Q2 and CLK_SM are the three pairs --in2 really checks).
- Not run: the soft-rule path of pairs._centreline (every trial kept the rule whole), and pair_gnd_vias' last change
  (class size first, the pad test), made after the server was stopped.

**Item 2, G0_D's via in SH702: gen/tune.py.** Its log line "In2.Cu: 1 bumps on a 1.6 mm run of G0_D": a meander bump in
the P30 tunnel's In2 segment splits it in five and the gate no longer sees a tunnel. **Run:** s2's board with the five
segments put back as one (nothing else touched) passes --gnss-keepout (tunnel_test/gnss.txt); the tree's tune on a
copy of s2's neg.kicad_pcb leaves both tunnels whole and logs "is a P30 wall tunnel: no meander on it" where live tune
bumps lane 0's (tuneA/, tuneB/). That A/B's own gate fails on both sides for another reason: tidy, run on the router's
negotiation snapshot, removed the tunnels' flank ground vias (they stand on s2's real board); not a result.

**Item 3, antipads below the floor (10 on s2):** 7 are ground vias inside holes (above), 3 are fast vias placed beside
another net's reference (RX2_N 0.55 mm from RF line ROW_BA_IN; Q0_N / Q2_N 1.66-1.69 mm from FFQB_A/B, 1.73 needed).
And gen/antipads.py compared full net names with short ones: **CLK_SM_P/N never had antipads**, and the SerDes lanes'
F/B tracks were never protected (s2: TX1_P and TX2_N run under RX2's In1 holes). Fixed; with the list made the
pair-leg list (antipads.leg_nets, P30 tunnel vias left unholed) the counts on s2's copper, antipads re-laid and
refilled (reap1, reap4): holed vias 19 -> 23 (names) -> 71; below floor 10 -> 19 -> 96 (44 by a reference, 52 by a
ground via); GND VIA UNJOINED 6 -> 9 -> 28. So yes: 86 holes fall below the floor that did not, all on vias that were
never laid for holes (REF_MON, U104's outputs, G0_MUX, INJ, SQ, OSCin, RX2): the list is right for lanes laid by the
rule and wrong to switch on for copper laid without it (DRONECHIRP_ANTIPAD_NETS=serdes is the old list).

**Item 4, return vias:** the rule and the helper above. The router's pairs: pair_gnd_vias by the same rule.

**launch_check --outer-ref** (new, the coordinator's option): RF and DIFF class tracks on F / B over the next plane,
gap included, designed voids and the pair's own antipads and vias left out. s2: 1,521 segments, 172 fail, of which
**4 have no In1 under the copper itself, all under RX2's antipads** (ROW_BA_IN, TX1_P twice, TX2_N: outer_s2.txt /
.json); the other 168 are other nets' vias beside the gap. la11g_p1: 18, gap only. Pod's board: 25, gap only.
**--in2's bridge rule** (S5's solve): a pair-width leg inside a "bridge ..." rule area is checked against In1 alone;
on s2 plus a synthetic 0.12 mm leg across the centre bridge the In3 failure goes and the In1 check stays
(bridge_test/). **Pod regression:** in a scratch mirror of the pod's gen/, tools/, sim/ and board (podmirror/, the
pod untouched), --in2, --return-vias and --gnss-keepout are byte-identical to the pod's own file with either hunk and
with both (pod/mirror_*.txt). Old and new live checkers agree on s2 (52 / 28 / 1) and la10_p13 (4 / pass / pass).

**B14, tools/route_grow_vias.py** (KiCad python; IN OUT [--report] [--keep FILE] [--no-pour-rule]): on a copy of s2,
1,462 of 3,587 vias are 0.30/0.15. With the pour rule: 97 grown (GND 33, rails 11, signals 53), DRC 76 items (2 + 74)
before and after. Without it and with the one via the first run's DRC named kept (grow_keep.txt): **272 grown (GND 47
of 232, rails 14 of 115, signals 211 of 1,115), DRC 76 (2 + 74) before and after**, --in2 / --return-vias / --gnss /
--outer-ref unchanged. The rest stay: another net's track 527, another via's pad 283, BGA escape 249, fast net 103,
outer reference 18, hole to hole 4, In2 reference 3, a pad 1, in a pad 1. Ground vias are taken first, then rails.

### 18.l Long-nets and rails helper (Layout agent 11's; from 2026-12-01 16:58; logs "(Layout agent 11, long-nets helper)")

Tree build/la11/long/tree (tools/route_tree.sh; give it an absolute path, a relative one fails at its `cd`). Diffs
against live gen/ in build/la11/long/*.diff. Scratch scripts in the session scratchpad's la11l/.

**Job changed at 17:15** (the coordinator's decisions on the strategy reviews, B2/B4): from "make the router finish the
long nets and the rails" to "plan the rails": In4 in the zone as a split plane from a table, a via at every supply pin,
the sense taps and heater trunks by plan, rails and GND off the router's list, gated on the planned board. Parts A-C
below are what the first 20 minutes found; the split-plane work follows under "The split plane".

**Running:** see the end of this subsection.

**A. The four long nets (PMCU_NRST, PMCU_SCL, PMCU_SDA, PPS_GPSDO): why they run out of budget.**
- **Cause (reasoned from gen/router.py, reproduced on a toy grid; not yet run on the board).** Grid.route's estimate is
  the octile distance at 1.0 a step. These joins cost some hundreds of steps more than that whatever the board holds:
  four or more vias at 40 each, the bridge on F.Cu at 1.6 or In2 at 1.6 x 1.3 (BRIDGE_SIG_RULE keeps B, In5 and In4 off
  the bridges), the turns. A* opens every state whose detour costs less than that excess; over 125 mm that is millions.
  route_power caps a net's last width at 1.5 M steps whatever autoroute's span/40 scaling asks (routes.py, "LONG_CAP"),
  and a signal has one width; negotiate's soft search has NEG_POP 400 k, and with NEG_SKIP_BUDGET a soft search out of
  budget is marked HARD and not tried again (la10_k2/s2 log 702-705: "neg PMCU_NRST: in pieces, 0 ripped () HARD 5 s").
  So neither pass can finish them, path or no path. Toy (80 x 235 mm, the cold slot with two bridges, 900 random
  tracks, 1,500 vias, a 130 mm join): the plain search took 4.06 M steps and 121 s to find its path.
- **The bridge is not what is short.** On la10_k2/s2's first.kicad_pcb, at y 25.5 the centre bridge (x 30-50) carries
  F.Cu 6 tracks (REF_MON P/N at x 30.8/31.2, two telemetry lines at 39.3/39.8, +3V3 1.5 mm at 46.1, ISNS_GNSS at 48.0),
  In2 7 (G0_MUX P/N 34.7/37.2, OUT0_P 37.9, RX_SEL 38.4, RX2_P 42.7, GNSS_EN 43.2, OUT3_P 44.4), In4 four feeds
  (+3V3_DLY 1.5 mm at 33.6, +3V3_PLL 1.2 at 36.0, +2V5_SMP 1.5 at 41.7, +3V3_RF 1.2 at 48.9) and B.Cu +5V_HEAT 1.5 mm
  at 45.2. The x 11-18 bridge: F 9, In2 1. The x 62-69 bridge: F 2 (+2V8_GNSS, +3V3 1.5 mm), In2 1 (RX2_N), In4
  +2V5_CML 1.0 mm at 65.4. The edge bridges: TX0 P/N on F at x 0.5/0.9; SNS_SDA/SCL on In2 and TX1 P/N on F at x 79.1-79.5.
  Free for planned lanes on the centre bridge today: In2 x 30-34 and 45-50, F x 32-39 and 40.5-45.
- **Built, off by default, not yet proved on the board:** gen/coarse.py (new) and hooks in gen/router.py (Grid.route
  hmap=), gen/routing.py (route_net) and gen/negotiate.py (soft_route hmap=). The grid is cut into 0.5 mm blocks; each
  layer's passable cells in a block fall into connected pieces, and the pieces are the nodes of a graph with the fine
  grid's exact connectivity (a join shut in that graph is shut on the grid). A* over it backwards from the goal gives
  each node's cost to the goal; the fine search uses that as its estimate. DRONECHIRP_LONG_MAP=<mm> (0 = off, the
  default): a join whose pieces lie further apart is searched this way; DRONECHIRP_MAP_RESCUE=1: so is any search out
  of budget; DRONECHIRP_MAP_VERBOSE=1 prints a line a map. Same toy: 255 k nodes and 17 s for the map, then 120 k fine
  steps and 3 s, the same 1,563-cell path with 2 vias. With the lanes now planned by hand the four nets no longer need
  it; it stays as an option for any other long join ("search budget" lines), and its "shut" verdict is a cheap exact
  test of whether a pad can be reached at all.
- **Measured on the board's planned copper (17:35; build/trials/la11l_pp parked before any routed net, forks in
  build/la11/long/park_plan/expA.log and expA2.log; one placement, pl_tap19 + rp12, no seed involved):**

  | net, routed in this order | plain search (1.5 M cap) | with the map |
  |---|---|---|
  | PMCU_NRST | whole, 47 s; alone it needs 1.195 M steps of the 1.5 M | whole, 13.5 s: map 183 k nodes 9.6 s, fine search 137 k steps; 153 mm on B.Cu, 4 vias, over the centre bridge on In2 at x 46.3 |
  | PMCU_SCL | in pieces, both ends out of budget | whole, 17.6 s (map 12.8 s, 132 k steps); F 14.5, B 81.6, In5 49.1, In2 6.6 mm, 8 vias, centre bridge In2 at x 45.9 |
  | PMCU_SDA | in pieces | in pieces, and not for length: U107.20 is walled in 106 steps by PMCU_SCL's planned track and pad and +3V3_DLY's planned track; U1001.T19's escape end in 118 steps by the F.Cu keep-out and TX_EN's and RX_SEL's planned escapes. Lanes alone will not close it: both pins need their escape planned |
  | PPS_GPSDO | (not run plain) | whole, 20 s (map 9.2 s, 101 k steps); B 123.7, In5 59.0, F 6.9, In2 7.2 mm, 4 vias, over the x 62-69 bridge on In2 at x 62.6 |

  So on empty planned copper a 125 mm join already takes 80 % of the budget, and every track laid before it pushes it
  over; the map brings it to a tenth. (The first fork, expA.log, ran the old search: the parked process had imported
  gen/ before the map was wired in; expA2 loads the tree's router.py and routing.py again. A parked state runs the code
  it was started with.)
- **Also in the tree:** routes._park takes EXEC=<file.py> in a request (the fork runs that script on the parked state),
  and DRONECHIRP_PARK_PLAN=<dir> parks the planned copper before any routed net: one planned build serves any number
  of search or via-spot experiments in seconds each.

**B. The sense taps: the reading holds.**
- Netlist (build/frozen_hw_rp12): ISNS_5V's only sense pad is U411.12 (INA3221 IN+1, pin type input); its current path
  is U1304.1/.8 (TPS2121 OUT), R1318.2 (0.02 ohm), C1324. ISNS_5V_BUCK: sense U1310.15 (INA3221 IN+2), R1337.1 (56 k),
  R1309.1 (100 k); U1303.9 (BIAS, power_in) is not sense-only. ISNS_3V3: U411.15. ISNS_HEAT: U1312.10 (INA226 IN+, pin
  type passive, so the pin type alone does not find it). VBUS_S: U1309.11 (IN-1), R1315.1 / R1341.1 (47 k), TP1307.
- Code: POWER_RE (routes.py) makes every ISNS_* net pwr5, whose widths end at PWR_W 0.2 mm, never SIG_W; power_pins()
  then denies every pin on a POWER_RE net its fan-out. So U411.12, a 0.5 mm pitch pin, has to be left by a 0.2 mm line
  with no fan-out via: 0.2 + 2 x 0.16 is over the pitch. Log: "FIRST PASS ISNS_5V: from U411.12: walled in (294
  steps)", pocket B.Cu 294 cells.
- **And no second try:** negotiate.negotiate's eligible() drops every net with a zone ("n in pour_nets"), as victim
  and as the net that searches. ISNS_5V and ISNS_HEAT have a POWER POUR, every precision rail has In4 feed pours, +3V3
  has its pours; the old repair after negotiation takes only RF nets and pairs (REPAIR_AFTER_NEG=fixed). So a rail's
  or ISNS net's pad walled in the first pass stays walled: nothing rips for it.

**C. The short rails and GND.**
- Every rail failure in la10_k2/s2's first pass is "walled in" after 16 to 2,352 steps with a pocket on the pad's own
  layer (+2V5_CML R431.1: F.Cu 134 cells; +3V3_DLY C154.1: B.Cu 143; +3V3_RF U1405.5/.7: B.Cu 656; +2V5_SMP
  C1476.1/R1418.1: B.Cu 2,352): the pocket holds no spot for a rail's via. Rails keep the 0.45/0.25 mm via
  (SMALL_VIAS=sig,bb), and Router.fanout (routing.py; a 0.25 mm line to a 0.45 via within 2.5 mm, pour nets only, inside
  the pour's outline first) had found none before the signals came. Then B's "no second try" applies.
- GND: autoroute's last step is R.route_net("GND", SIG_W, layers=(0,), allow_via=False): a GND piece with no F.Cu
  cell gives "no cells on the allowed layers" and ends it. s2's DRC lists 18 GND items: U712.5/EP and U812.5/EP (B.Cu,
  the P28 tap switches), C1321.2, R409.2, R169.2 / U1402.12, C1402.2 / R1401.2, R122.2 / R121.2, R410.2, C1061.2,
  R1424.2, and F/B fill islands.

**The split plane and the planned rails (from 17:15; state at 18:30, results below as they land).**
- **What is built (tree build/la11/long/tree; patches build/la11/long/*.diff against the tree's base, new files in
  build/la11/long/new/; build/la11/long/mkdiffs.sh remakes them and says whether live still equals the base):**
  - **gen/railplan.py (new)**, on with DRONECHIRP_RAILS_PLANNED=1 (default 0). Its docstring is the reference. In order
    of a build: (1) **the table** gen/in4_plan.json (DRONECHIRP_IN4_PLAN names another): polygons {name, rail, layer,
    priority, pts, reach, anchors} and spines {name, rail, poly, from, w, pts}; a polygon whose anchor pad moved over
    0.05 mm, or whose "reach" pad is no longer inside it or no longer on its rail, is refused with an "IN4 PLAN REFUSED"
    line and the build goes on without it. routes.supply_pours lays the table's polygons in place of IN2_POURS' entry
    for each rail it names. (2) **Spines** (in routes.power_hops, under the late escapes' reservations, before the
    hops): a planned In4 track from the rail's shunt pad to the bridge's lane ("free" points), over the bridge and
    along the polygon to each point, searched on In4 inside the polygon so it steps round a jack or a filter can's
    pins. A pour lets other nets' vias through and a 2-4 mm strip can be cut by them; a track cannot. The hop plan
    gen/hop_plan8.json is not used for a rail the table names (its trunks cross the new polygons); those hops are
    searched from the polygon and come out as the last millimetres to each load. PREC_POUR's feed pours and
    POUR_SPINES' +2V5_CML bar are off for the table's rails. (3) **Sense-only pads** (railplan.sense_pads: an INA's
    IN+/IN-, a pin of type input, a resistor of 1 kohm or more, a test point, on a rail / ISNS / input net; 108 pads on
    33 nets on rp12) keep their fan-out (routes.power_pins) and are joined first, at 0.15 mm with the signals' via, over
    30 mm with gen/coarse.py's map (DRONECHIRP_TAP_MAP). (4) **The rail pass** (railplan.rail_pass, at the end of
    routes.plan_and_route, before any signal): a second fan-out for pour-net pads off their pour; **a ground via
    within 1.5 mm of every SMD ground pad** (gnd_pass, DRONECHIRP_GND_VIA_MM); the rails' short connections first
    (near_pass, 3 mm); then every rail, ISNS, input and heater net still in pieces at the rails' link widths (0.3 / 0.2
    / 0.15 mm; the hops and polygons carry the current), widened after, with the power class's companion vias; a report
    ("RAIL PLAN" lines, <out>/rail_plan.json). (5) **routes.autoroute takes no net of kind pwr, pwr5, vin, heat or gnd.**
  - **Vias:** every via these passes lay on a rail or ground is 0.45/0.25 mm and stands beside a pad, never in one
    (the via ban over every pad is not lifted). The small-via second tries exist behind DRONECHIRP_RAIL_SVIA=1 (off: the
    coordinator's rule); a sense tap uses the signals' 0.30/0.15 (DRONECHIRP_RAIL_TAP_VIA=via for 0.45).
  - **Tools (tree tools/, new):** in4_dump.py (KiCad python: a board's zones, tracks, vias, pads as JSON),
    in4_plan_fill.py (fills reach and anchors of a hand-drawn draft from a dump; lists pads near an edge, other rails'
    pads inside, polygons too close), in4_census.py, rails_unconnected.py (the DRC's unconnected items on rails and
    GND), rails_rules.py (the coordinator's five rules counted on a board), rails_gate.sh NAME (the planned-board gate;
    run from the repo root; results in build/la11/long/gates_NAME/summary.txt).
- **The table for pl_tap19: gen/in4_plan_v3.json** (v1 = in4_plan.json: cluster polygons and DLY's strip; v2: + strips
  for PLL, SMP, RF; v3: the strips' edges moved clear of the In5 lanes of build/la11/lanes/v5.json). In4 polygons:
  DLY (one polygon: x 25.6-29.2 from the bridge to y 109, its block x 30-47.2, y 119.3-131), PLL (x 33.2-35.5 to y 50,
  x 29.6-32.35 to y 69.8, its block x 34.5-44.9, y 69.8-80.4), SMP-N (x 41.6-44.4 to the samplers' band y 52.9-61) and
  SMP-S (x 45.8-54.2, y 95.5-105.6), RF-A (x 52.6-55.0 to y 62.6, its block x 42.5-53, y 61.3-69.5), RF-B (x 35-46.6,
  y 84-97.9) and RF-far (the old U, y 113-140.5, notched for DLY's block), CML-E with its stem from the x 62-69 bridge,
  CML-W, CML-C. **In4 over the centre bridge: DLY 1.5 mm at x 31.8, PLL 1.2 at 34.3, SMP 1.5 at 43.0, RF 1.2 at 48.9:
  5.4 mm of 20 (0.27; THERMAL_IN4_CENTRE is 0.30), as before; CML 1.0 mm at x 65.4 on the x 62-69 bridge.**
- **Why not one polygon a rail everywhere:** the loads interleave and In4 is one layer. SMP's south loads (U1403) lie
  beyond RF-A and the PLL; RF's B and far blocks beyond the PLL and SMP-S; CML's three blocks are cut apart by every
  north-south feed. Each of those is its own polygon, joined to its rail by a searched hop at the hop's width (a
  computed jumper on F/B/In4). One polygon each would need a second supply layer or parts moved.
- **Which polygon depends on which parts (the anchors; move one and the polygon is refused until redrawn):** each
  polygon's "anchors" in the table name up to four of its own pads. By block: DLY on U105, C152-C158, U107.21; PLL on
  U102 and C107-C112, C1463-C1471; SMP-N on U710, U810, U1401, R710-R716, R810-R816 and their capacitors; SMP-S on U1403,
  R1414-R1418; RF-A on U104, U1405; RF-B on U101, U1404; RF-far on U203, U303, U204, U304; CML-E on U301, U302; CML-W on
  U201, U202; CML-C on U103. The strips also pass J702, J1402 and the filter cans FL2401-FL2403 (DLY), U1407 (PLL), U901
  (SMP) and U811 (RF): a move there needs the spine searched again, not the polygon redrawn.
- **Measured before any of this (the planned base la10_p13, copied to build/trials/la11l_base; gates in
  build/la11/long/gates_la11l_base):** 270 unconnected items on rails and GND (127 digital / 17 cold end / 126 zone;
  +3V3 117, +3V3_ETH 17, +3V3_RF 17, +VIN_BUCK 17, GND 15, +3V3_DLY 14, +2V8_GNSS 11, +5V 10, ISNS_5V_BUCK 10 ...);
  dc 10 PASS, 1 FAIL (+2V5_SMP 1.059 %); In4: +3V3_RF in 32 zones, +3V3_DLY in 26, 559 mm of tracks. Rules count
  (tools/rails_rules.py): ground pads with no ground via within 1.5 mm 264 of 1,302; exposed ground pads with fewer
  than 4 vias 29 of 45; via holes in component pads 158 (59 + 30 on capacitor pads: the FPGA's decouplers on its ball
  vias and P26's shared vias; 13 on can rings, 8 on filter cans); IC supply pins with no decoupler within 2 mm 166 of
  229; rail and ground vias under 0.25 mm drill outside the ball grids 88.
- **The router's own rail pass run first (an experiment on the parked base, build/la11/long/park_plan/expB.log):**
  554 joins missing on the planned copper (the router's count) -> 21 after the rail pass run before any signal (1,593
  s) -> 20 with the small via and 0.15 mm as well. So order closes 96 % of it; the 20 left are pins walled at the pad:
  C1204.1, U1420.8/.9, U1407.10, U107.23, C1344.1, U1310.1, U105.18/.19, U1405.5/.7/.14, U1404.14, C1437.1, C104.1,
  U1305.7, U1313.9, U1311.7, U1310.15, U1309.11, U1304.2, J1201.A4/B9, and +5V's 106 mm tap to R425.1 (out of budget).

## 19. ECP5 layout agent 12 (2026-12-01, from 18:58; updated as results land)

Takes over §18 (Layout agent 11 and both helpers stopped at about 19:00 with no hand-back). Work dir build/la12/.
The method is §18.0's, unchanged. Log bullets: CLAUDE_CODE_CHAT.md, "ECP5 layout agent 12".

### 19.0 Where §18 stopped (established 19:05)
- Live gen/ layout code = HEAD = la10_k2's. No half-edited file anywhere.
- **build/la11/m1/tree** = the lane tree + every diff of 18.g + Layout agent 11's edits to 18:53 (pairs.FAN_STRICT,
  the lane table's "pre", the lane server's hot reload). Its last table build/la11/lanes/v9.json: 17 lanes, 0 refused.
- **build/la11/long/tree** holds the rail plan (18.l), not yet in m1.
- **Placement:** nothing frozen; trial build/la11/pl_c2.json (base + T1's heaters + the ADC group + rp14's 42 parts).
- **Stopped:** la11_b0 (redundant with la10_k2), la11l_rp4p (parked, unserved). **Left to finish at nice 15:**
  la11l_rp2 / rp3 / rp5, la11_pl5; la11_lanesrv2 parked.

### 19.1 Running
- **la12_f1** (from 19:39): the first planned build on the frozen placement, from build/la12/tree (lanes v9, B12, local
  fiducials, the SMA move; no rail plan); pid file build/trials/la12_f1/pid (a process-group id).
- **The lane server** la12_lanesrv (from 19:42; rp15 freeze, md5 1459f0dd): drop a table into build/la12/lanesrv/,
  NAME.log appears; `touch build/la12/lanesrv/stop` ends it.
- **mech/build.py** (from 19:56; pgid in build/la12/mech/build.pid): the cover for the frozen placement.
- **Helpers:** the gates helper (agent, from 19:06; §19.g; tree build/la12/gates/tree, builds la12g_*). The rails
  helper (§19.r) handed back at 20:05; its fold 1 is in live (and the lane guard's own-pad fix of 20:20); its **la12r_f4** (frozen placement md5 1654c95a, rp16,
  lanes v11, In4 table v5, every rail fix; from its tree build/la12/rails/tree) and that build's queued gate
  (CAVITY=1, waiter pgid in build/la12/rails/gate_la12r_f4.pid, results build/la12/rails/gates_la12r_f4/summary.txt)
  are mine now. Its next steps are in its 19.r "Next".
- **la12_m3** (20:21-21:35, stopped): the full planned board on table v5 with the old lane guard (16 of 20 lanes);
  superseded by rails helper 2's la12q_v6h (table v6, guard "carve": 20 of 20 lanes, every spine, both CML jumpers).
- **Rails helper 2** (agent, from 20:12; §19.r2; tree build/la12/rails2/tree, builds la12q_*): +2V5_CML's dc, the PLL
  spine, dc and cavity on the planned board.
- Inherited and left to finish at nice 15: la11l_rp5, la11_pl5; la11_lanesrv2 parked (to stop).

### 19.2 The freeze (19:39)
- **hardware/placement.json** = hardware/placement_base.json + 7 STEPS in tools/make_placement.py (netlist rp15,
  build/frozen_hw_rp15; 1,404 parts; md5 1459f0dd; `--check` passes). Steps: t1_heaters, adc_group, rp14_parts,
  decap_at_pins (24), rp15_parts (11 added; R1437 / R1438 1206; C904; R1027), sma_spacing (J101 33, J402 47, D101,
  R101), planned_via_room (R181). Later changes are further steps at the end; never edit a step in place.
- rules_check (rp15): decap 1 (U202.5, rp16), choke_bypass PASS, jack_spacing PASS.
- My tree's gen/ carries the outline and mark changes that go with it (SMA_X, SMA_BRIDGES, LOCAL_FIDUCIALS); they reach
  live gen/ at the fold, after which mech/build.py must run with MECH_PLACEMENT=hardware/placement.json (the cover's
  holes follow J101 / J402) and the mech default should name hardware/placement.json.
- **Waiting:** rp16 (U202.5 / U302.5 capacitors, EMMC_* into HS, a heater-supply cut near U1311 that adds parts
  there: a delta step); T2's thermal check of the frozen board.

- **Step 8, rp16_parts (19:50):** rp16 (build/frozen_hw_rp16, Schematic agent 4; 1,410 parts) adds C298 / C398 at
  U202.5 / U302.5, and the heater-supply cut by U1311 (U1314, C1366, R1351, D1304 by R1342.1). hardware/placement.json
  = base + 8 steps, md5 1654c95a. rules_check (rp16): decap PASS (0 of 251), choke_bypass PASS, jack_spacing PASS.
- T2 passed the rp15 freeze thermally with nothing to move (P2f 3.44 ps, Ls 0.0151 dB, Tj 108.6 / 124.3 C).
- **Step 9, planned_copper_room_2 (20:11):** C832 off lane G1_MUX's planned F.Cu line (to the bottom beside C833), R552
  0.4 mm north off R150.2's planned escape: base + 9 steps, md5 6d3bda5c. decap, choke_bypass, jack_spacing PASS.
  Refusals left on the frozen board are older than the freeze: PIN VIA REFUSED R814.1, U1202.7, U1304.11, U1311.11;
  CLU GND VIA REFUSED (34.25, 83.00), (41.12, 81.88). Why the four pins have no planned via (the gates helper,
  build/la12/gates/scripts/pin_via_why.py): U1202.7, U1311.11, U1304.11 are boxed in by their own chip's neighbouring
  pins and passives within 1.3 mm (the router takes them); R814.1 by C1410, R1406 and R813 (a nudge or a longer stub, if
  the router can't).

- **Step 10, rp17_parts (20:57):** rp17 (build/frozen_hw_rp17; the squarer unfitted) adds R182 at (37.78, 82.55) B by
  U101.11: base + 10 steps, 1,411 parts, md5 3b6e701f; the three placement rules PASS.

### 19.2b Lanes on the frozen board (lane server build/trials/la12_lanesrv, tables build/la12/lanesrv/)
- v9 on the frozen board: 16 of 17 laid; GNSS_EN refused ("walled in (607112 steps) from R902.1: no region"); it laid
  on pl_c1 by In5 at x 36.5 from y 49.6 to 33.8, now beside T1's heater R547 (38.5, 37.0 B).
- **v10** (build/la12/lanes_v10.json) = v9 + REFCLK, REFCLK1 (4 mm F.Cu joins from the DC blocks to the BGA escapes'
  exits) and P2C_CLK (C137 / C138 to G2 / F1, 27 / 29 mm, 3 vias a leg): 19 of 20 laid, GNSS_EN refused.
- U104's OUT3 and OUT0 legs carried 4 / 3 and 5 / 4 vias: revb_plan.refclk_cross's V_P2 (P back up to F at the
  blocks). Fixed by DRONECHIRP_LANE_CROSS=1 (default): the cross leaves P on In2, one via a leg (la12_f3 shows it).
  Expected then: OUT3 3 / 3, OUT0 4 / 4, OUT1 5 / 5 (its U104 wall escapes and two mid-route via pairs).
- Mid-route via pairs (each pair hops In5 -> In2 for the cold slot's bridge): v12a (In5 at 2.0 for OUT0/1/3): OUT3
  1 -> 2, OUT1 3 -> 2, OUT0 2; v12b (3.0): OUT0 5. No gain: v11 kept. Fewer would need In2 room on the centre
  bridge, which the 5 Gb/s lanes take first.

- **v11** (build/la12/lanes_v11.json = live gen/lanes.json, 20:00): v10 with GNSS_EN's corridor open on F.Cu and
  B.Cu over x 20-60, y -17-60 (confined to its pads' 3 mm squares on F / B it had no way across): **20 of 20 laid.**

### 19.2c Live gen/ and tools/ (folded 19:52-20:00)
- Live gen/ = build/la12/tree's layout code (m1 + 18.g + 18.l's rail plan + my outline / fiducial / default-path
  changes) + the rework hooks; gen/lanes.json = v11; refill_only runs tune.lane_match before tune.match. The helpers'
  gen/ diffs are still to fold (19.g, 19.r). build/la12/live_before_fold/ holds live's files as they were.
- tools/: route_gates_planned.sh, route_gates.sh, route_lane_gate.py, route_rules_gate.py (the gates helper's), the
  rail-plan tools in4_* and rails_* (forked), route_rework.sh. rules_check.py and launch_check.py folded and pushed.

### 19.2d Step 5's tool (ported, not yet run)
- gen/rework.py (from the pod's): `gen/board.py --rework SRC --rip NET,NET`: the plan rebuilt, SRC's router copper put
  back item for item but for the nets named (a pair's partner added) and anything meeting the new plan's copper, then
  autoroute for the rest. tools/route_rework.sh NAME SRC NETS [VAR=value] (TREE= a frozen tree) runs one step at nice
  15 into build/rework/NAME and appends it to tools/route_rework_recipe.json; `--record NAME` writes its result.
  At most 15 nets a step (pairs once).

### 19.2e The owner's guidance (the coordinator, 20:25) and where each item stands
- **Spend:** one helper at a time (rails helper 2); machine runs over agent turns; step 4 waits for +2V5_CML's dc.
- **Via in pad** allowed (Epoxy Filled & Capped): rules_check via_in_pad lists them for the order. JLCPCB's pages: Epoxy
  Filled & Capped "0.15 to 0.55 mm"; the free POFV upgrade "Via hole size: 0.2 to 0.5 mm"; the impedance page "Min. Via
  0.2mm". The ball field's 0.30/0.15 is 10.7:1 with a 0.075 mm ring. Trial la12_sv40 (DRONECHIRP_SVIA=0.40,0.20)
  against la12_sv30: the escape plan is the same at both (327 segments, 226 vias, 0 conflicts); the escape routing's
  outcome decides whether the ball field goes to 0.40/0.20.
- **JLCPCB's multilayer guide, as rules_check rules (pushed; gated on the ECP5):** spacing_3w, acid_trap, stitch,
  in5_split (19.2e's numbers on la10_k2/s2 are in the chat log, 20:31-20:40); fiducials (three a side) was there.
  To act on before or in step 4: the digital region's In4 +3V3 pour edge under the SDRAM / SD lines on In5 (in5_split);
  right-angle corners (a miter post-pass in the refill: not written yet); DRONECHIRP_SPACING_HS (off by default) for a
  3W trial seed.
- **FR4 TG170** in mfg/fab_notes.py (pushed by the release agent).

### 19.3 Rules decided today (docs/SIMULATION_PLAN.md §5, shared)
- The fast single-ended class's return vias (1.5 mm where the reference plane changes; BGA ground-ball vias count).
- Power and ground via sizes by role: trunks 0.60/0.30 with one via per 1.0 A (0.30 drill) and two at least a layer
  change; other power and ground vias 0.45/0.25 or more outside a ball field; ball fields 0.30/0.15; grow after closure.

### 19.r Rails helper (ECP5 layout agent 12's; from 2026-12-01 19:07; logs "(ECP5 layout agent 12, rails helper)")

Tree build/la12/rails/tree (a copy of build/la12/tree, Layout agent 11's m1 tree + the rail plan of 18.l merged).
Pristine copies of the files I edit: build/la12/rails/base/. Diffs for the hand-back: build/la12/rails/diffs/
(build/la12/rails/mkdiffs.sh remakes and verifies them). Gates: build/la12/rails/gates_NAME/summary.txt
(my tree's tools/rails_gate.sh: 18.l's gate + tools/rules_check.py --gate, rails_rules, supply_vias, lane_ref_check,
the lane gate). Builds: build/la12/rails/launch.sh NAME TABLE [VAR=value] (pl_c2 + rp14, the kept settings,
DRONECHIRP_TRIAL=NONE, load-gated), trials la12r_*.

**Running:** see the end.

**1. The predecessor's last trials (18.l), gated with build/la11/long/tree/tools/rails_gate.sh, CAVITY=0**
(pl_tap19 + rp12; outputs build/la11/long/gates_NAME/):

| trial (In4 table) | rails unconnected | dc | +2V5_CML | +2V5_SMP | RAIL PLAN joins missing before -> after | GND off the planes |
|---|---|---|---|---|---|---|
| la11l_base (old pours) | 270 on 20 nets | 10 PASS 1 FAIL | 0.839 % | 1.059 % FAIL | - | - |
| la11l_rp2 (v1) | 34 on 11 nets (GND 13, +3V3_RF 6) | 10 PASS 1 FAIL | 1.193 % FAIL | 0.846 % | 343 -> 19 on 10 nets | 188 -> 156 |
| la11l_rp3 (v2) | 33 on 9 nets (GND 14, +3V3_RF 7) | 10 PASS 1 FAIL | 1.607 % FAIL | 0.618 % | 340 -> 16 on 8 nets | 191 -> 162 |
| la11l_rp5 (v3) | 40 on 13 nets (GND 16, +3V3_RF 7) | 9 PASS 1 FAIL (+5V_HEAT not solved: ISNS_HEAT open) | 1.779 % FAIL | 0.565 % | 343 -> 22 on 12 nets | 193 -> 180 |

rp5's ground pass: 251 SMD ground pads with no ground via within 1.5 mm, 32 given one, 219 left. Why (a fork of my
parked la12r_park1, build/la12/rails/park1/test1.log, scripts/diag_gnd.py): of 178 pads short there, 75 (the twelve
band filters FL2101-FL3403, 5-7 ground pads each, and R3391-R3393) lie wholly inside the filter rows' F.Cu keep-out
(routes.BANK_KEEP), so no stub can leave them; most of the others had a spot once searched by the pad's edge
(Router._via_spot searched 1.5 mm from the pad's centre); the rest are walled by the via ban round fine-pitch pins,
many of them the pins of chips whose paddle had no via (the TPS7A94s' sub-pads, the HD3SS3212s' turned grid),
now fixed. The filter pads are left to the bank's own design (its keep-out is deliberate; not mine to lift).

The table fixes +2V5_SMP (its own strip and spine) and breaks +2V5_CML: U201 (CML-W) and the first ADCLK944 (CML-C)
hang off CML-E by a searched hop, 1.0 mm on In4 for 37.6 mm (rp2: 15.4 mV) or 72.2 mm (rp3: 27.5 mV). On v1-v3 the
PLL strip (x 29.6-32.35, y 50.4-69.8) stands between CML-C and CML-W on In4, so the hop goes round it.
In4 census rp2: +3V3_RF 3 zones 1,801 mm2, +2V5_CML 3 / 671, +3V3_DLY 1 / 562, +2V5_SMP 2 / 201, +3V3_PLL 1 / 80;
centre bridge In4 5.4 mm of 20 (0.27). launch_check --return-vias: 1 failure on each (base 0); --in2 4 (as base).

**2. My tree's changes so far (diffs in build/la12/rails/diffs/, against build/la12/tree as copied):**
- gen/routing.py: an exposed pad drawn as one big pad with smaller pads of its net inside it (Texas DSC0010J, the
  TPS7A94s) no longer bans vias in itself; ep_vias' and tab_vias' grids are turned with the pad (the HD3SS3212s'
  1 x 3 mm paddles, turned 90 degrees, had every via outside the pad); a paddle point whose cell is banned is tried
  up to 0.15 mm off; "EP VIAS SHORT" / "TAB VIAS SHORT" lines name a pad left short.
- gen/railplan.py: gnd_pass searches by the distance from the pad's edge (the rule's measure; it searched 1.5 mm from
  the pad's centre); supply_pass (a via of the rail within 1.0 mm of every IC supply pin or of its decoupler, laid
  beside the capacitor); fet_tabs (vias of their net in the heater FETs' drain tabs and a far-side patch of that
  net over them, without which tidy takes dangling vias out); a companion via on every trunk layer change (a rail
  track 0.4 mm or wider on two layers through one via); jumper spines ("from_poly"/"to_poly"/"layers": a planned
  hop between two polygons of a rail over F/B); the lane guard (In5 barred under and within 0.5 mm of a rail's In4
  pour during the lane pass; In4 over the laid In5 lane copper given to GND in the owner map so no rail or other
  track crosses a lane's reference later); sense taps on the rails' 0.45/0.25 via (class size).
- gen/routes.py: the lane pass wrapped in railplan.lane_guard_before/after, the lane table's pre laid first
  (planned_lanes skips a pre already laid); DRONECHIRP_PARK_SPINES=<dir> parks just before the spines (a trial
  hook, as PARK_RAILS); the heater drain pours drawn to
  135 mm2 with their fill 0.5 mm off other nets (COLL_POUR_AREA, COLL_POUR_CLEAR; thermal agent T2's pass of the
  frozen placement assumes 120 mm2 and 0.5 mm to supply copper).
- gen/holes.py: drill_of_pad knows the 0.60/0.30 trunk via.
- gen/railplan.py, the via rule by role (the coordinator, 19:50; docs/SIMULATION_PLAN.md 5): trunk_vias grows every
  rail layer change where a track of 0.5 mm or more ends to 0.60/0.30 (exact clearance tests) and adds companions to
  at least two and to the rail's current (routes.power_amps) at 1.0 A a 0.30 mm drill (0.7 A a 0.25); pad fan-outs of
  rails and ground and the ground stitches stay 0.45/0.25, the ball field 0.30/0.15; the gate counts each.
- gen/in4_plan_v4.json: v3 + two +2V5_CML jumpers on B.Cu at 2.0 mm (CML-E to CML-C, CML-C to CML-W).
- gen/in4_plan_v5.json: v4 on the frozen placement (hardware/placement.json md5 1459f0dd, rp15): every polygon's
  anchors and reach hold there; reach and anchors refreshed (tools/in4_plan_fill.py on the placement's pads,
  build/la12/rails/frozen_pads.json). 17 +3V3_RF pads (U412/U413, U712/U812 and their capacitors) stand inside
  CML-W/E with no RF polygon: the rail pass joins them thin.
- Synced from build/la12/tree at 19:48 (untouched by me): board.py, outline.py, placement.py, revb_plan.py; routes.py
  3-way merged (their local fiducials' keep-out). The diffs carry my part only.
- tools: in4_dump.py reads the board's frame (boards from this tree sit at (30, 97); it assumed (25, 105));
  rails_gate.sh writes build/la12/rails/gates_NAME and adds rules_check --gate, supply_vias, lane_ref_check and the
  lane gate, via_roles and drain_pours; new supply_vias.py, lane_ref_check.py, via_roles.py, drain_pours.py.

**3. Tests on the parked la12r_park1 (pl_c2 + rp14, the state just before the rail pass; logs park1/test*.log):**
- gnd_pass from the pad's edge: 174 ground pads short, 28 vias laid in that state (the filter rows' 75 pads cannot
  be reached; the paddle fixes were not in that state).
- supply_pass: 38 IC supply pins with no via of their rail within 1.0 mm of the pin or its decoupler, 11 given one,
  27 left (fine-pitch pins with no spot: U1419/U1307/U1308's IN pins, U105, U1405, U811/U711).
- trunk_vias (the via rule by role): 51 trunk layer changes on 16 rails; 70 vias grown to 0.60/0.30, 30 stay
  0.45/0.25; 16 changes short of the rule (a single via where no companion fits). 196 s in that version; the
  copper is indexed now.
- fet_tabs: no via fitted (the tab's own copper was not lifted; fixed); the B.Cu jumpers for +2V5_CML found no way
  in that late state (B.Cu full of fan-outs by then); in a build they run before the fan-outs, at the spines.
- la12r_v4a (pl_c2, table v4) stopped at 19:57 (superseded by the frozen placement); log kept at
  build/la12/rails/la12r_v4a_log.txt. Its broad lane guard (In5 barred under every In4 pour, the digital +3V3 ones
  too) refused OUT0, REF_MON, DLY_OUT and GNSS_EN, so the guard now covers only the table's rails. The lane vias it let
  stand in the strips' bars blocked the RF spine (1 of 5 legs), so lane vias are now barred inside the table's pours.

**Running at the hand-back (20:02):** la12r_f4 (frozen placement md5 1654c95a, rp16, lanes v11, In4 table v5, all of
2 above; stop with kill -- -$(cat build/trials/la12r_f4/pid)) and its gate, queued with CAVITY=1 (waiter PGID in
build/la12/rails/gate_la12r_f4.pid; results in build/la12/rails/gates_la12r_f4/summary.txt). la12r_park3 stopped.
Not yet seen on a frozen build: whether the B.Cu jumpers for +2V5_CML find a way at spine time (log "IN4 JUMPER"),
and so whether dc passes; the lane guard's effect on lanes v11; the trunk-via, ground-via and supply-via counts.
Next: read f4's summary. If the jumpers are NOT LAID, try park2/park3-style variants (build/la12/rails/park3/v5a.json:
B and F, larger box; v5b.json: CML-E straight to CML-W) with scripts/test_spines.py on a DRONECHIRP_PARK_SPINES build.

### 19.g Gates helper (ECP5 layout agent 12's)
(from 2026-12-01 19:06; logs "(ECP5 layout agent 12, gates helper)". Tree build/la12/gates/tree, a copy of
build/la12/tree; pristine copies of each file before my first edit in build/la12/gates/base/; diffs for the hand-back
in build/la12/gates/diffs/; jobs' process-group ids in build/la12/gates/jobs/*.pid.)

**Running: nothing** (handed back about 20:32 at agent 12's request, one helper at a time). Stopped by their PGIDs:
the gate waiters for la12_m3 and for my trials, and my planned trials la12g_t1 (in its refill) and la12g_t2 (in its
trial stage); their directories are deleted. Agent 12 gates la12_m3 itself with the folded scripts. Done earlier:
tools/route_gates.sh on a copy of la10_k2/s2 (out/s2gates/summary.txt: the script runs end to end; rules gate 8 of 11
failing, label_check 36 of 36).
**Planned pass of se_return_vias, as far as the trials got** (la12g_t1 rp15/pl_f4, la12g_t2 rp16/frozen placement, both
"copper: fast single-ended vias (planned)"): 0 added, 11 had one, 25 keep their reference, 6 without a spot, 95-96 joined
on one layer (escapes and pad vias whose other side the router lays). The 6 are not yet looked at; the likely cause is
the exit band's via ban round the ball fields, lifted when the router starts (restore_novia), where the router-stage
pass runs again.

**Fold state (20:32): everything is folded into live** (checked: live tools/ equal to my tree's; each of diffs2/'s gen/
diffs reverses cleanly on live gen/). Nothing of mine is left unfolded but the diagnosis scripts in
build/la12/gates/scripts/ (not repo tools).

**Fold state (20:12), for the record:** rules_check.py, route_lane_gate.py and both gate scripts are folded into live (agent 12).
The gen/ diffs are rebased onto live gen/ as of 20:10: base build/la12/gates/base2/gen/, diffs build/la12/gates/diffs2/
(fastvia, routes, router, routing, negotiate, gndfinal, board), patched files build/la12/gates/rebase/gen/; each
reproduces with patch, compiles, and carries the same lines as diffs/. New file tools/route_rules_gate.py.

**Done (19:40), in my tree, diffs in build/la12/gates/diffs/ (each reproduces the tree's file with patch):**
- **tools/route_lane_gate.py:** a table's `"pre": "all"` had been read letter by letter (it gated the "nets" a, l, l);
  new key `"whole": [nets]`. la11_pl5: 20 nets of 17 lanes gated, 0 in pieces; OUT0/1/3 whole. After the DC blocks,
  REFCLK_P/N, REFCLK1_P/N (2 pieces each) and P2C_CLK_P/N (3) are open: agent 12 lays them as pair lanes.
- **tools/rules_check.py (shared; checked on a mirror of the pod's board, podmirror/):** lands() joins pads of one number
  that touch; exposed() and fiducials read lands. The TPS7A9401s had failed as 0.28 mm pitch parts because each of
  their ten pins is two overlapping pads of one number (DSC0010J), not because of the split exposed pad. The real list
  needing two local fiducials: U1001, U1505, U1101 (33 parts at 0.5 mm reported). New rule **fast_se_via** (gated): a
  via of the HS class or the eMMC's lines (by name, until they are in HS) joining two layers with no GND plane in common
  needs a ground via within 1.5 mm (plane map per board and layer count). s2: 109 of 240 fail; la11_pl5: 6 of 41.
  fast_via_gnd stays gated at 1.0 mm (the coordinator's) and reports the auditor's "1.5 mm or the partner via"
  beside it (s2: 20 fail at 1.0, 5 of them also at 1.5-or-partner). layer_marks also says whether the file's setup holds a
  stack-up. Pod: only the three TPS7A9401 fiducial rows go and its EP boxes take the small panes; counts unchanged.
- **tools/route_rules_gate.py (new, forked):** rules_check's copper rules as this board's gate; called by
  route_gates_planned.sh and route_gates.sh, with label_check (and pair_planes on the planned board).
- **Lane gate, via counts (20:05, the coordinator's rule):** `--board B` lists each pair lane's vias leg by leg (board
  mm, joined layers), gates equal counts on the two legs, reports the layer changes (aim 2). Both gate scripts pass it.
  la11_pl5 (v9): OUT3 5/4 and OUT0 4/3 (the old cross's V_P2), REF_MON 6/7; the other seven equal.
- **Diagnosis tools** (build/la12/gates/scripts/): in2_causes.py BOARD ROOT (every --in2 miss with what makes it, grouped,
  with live launch_check's bridge rule); pin_via_why.py BOARD REF.PIN ... (replays routes.pin_vias' search against the
  pads: R814.1, U1202.7, U1311.11 are boxed in by their own chip's pins and passives' pads; U1304.11 has 11 spots clear
  of pads that the router's hole rules or U1304.10's via refuse).
- **gen/routes.py se_return_vias** (after the planned copper and after return_vias; DRONECHIRP_SE_RETURN=0 off);
  gen/fastvia.py keeps_reference / se_refs / gnd_site(hi=); a cost knob DRONECHIRP_SE_VIA_EXTRA (default 0, off) in
  router.Grid.route, routing.route_net and negotiate.soft_route.
- **gen/board.py stackup_block:** the stack-up printed on User.Comments beside the board (layer_marks wanted it).
- **via_size by role (19:55; SIMULATION_PLAN 5, the coordinator's):** (c) a ball field (BGA_FANOUT) 0.30/0.15, listed
  (order_ball_vias.txt); (a) a trunk via (a 0.5 mm or wider track ends on it, or within 1.0 mm of a regulator's power_out
  pin) at class size, its net's trunk vias within 1.6 mm one layer change of at least two and enough for the rail's
  current (build/power_budget.json's regulators, across 0.1 ohm shunts; VIN 3.5 A, VBUS 3 A, a heater string 0.6 A) at
  1.0 A a 0.30 drill, 0.7 A a 0.25; (b) every other power or ground via 0.45/0.25. Gated in rules_check for both boards
  (the pod: no current table, two vias a change only; its --gate count 11 -> 12). la11_pl5: 79 trunk vias in 64 changes,
  all under size, 53 on one via, 15 short of the current; 131 (b) vias under 0.45/0.25 (GND 96, +3V3 35); s2: 347 /
  239 / 186 / 123, (b) 173. **The router to match (b):** return_vias, pair_gnd_vias, se_return_vias and gen/gndfinal.py
  lay their ground vias at 0.45/0.25, 0.30/0.15 only in a ball field (routes.small_via_ok;
  DRONECHIRP_RETURN_VIA_SIZE=small: as before). Not yet tried on a routed build.
- **Copper rules on la11_pl5** (rp12, the old project patterns): FAIL ep_vias 31 of 61, gnd_pad_via 217 of 1,398,
  via_size 1,741 under size + 34 single-via trunk changes, netclass (5 rails in Default; PASS with live project.py's
  patterns), layer_marks (no printed stack-up), fiducials (U1001, U1505, U1101), fast_via_gnd 8 of 87, fast_se_via 6
  of 41; PASS launch_void, edge; via_in_pad 368 holes listed for the order notes. label_check 36 of 36 (s2 too);
  hardware/'s board (2026-11-26) has no labels at all.
- **Net classes:** the router needs no change for Schematic agent 4's classes (rails "pwr" like +3V3, VBUS/VBUS_S and
  ISNS_* "pwr5" at 0.3-0.8 mm, heater strings "heat"); the eMMC's EMMC_* nets are in no class (agent 12 asked for HS).

### 19.r2 Rails helper 2 (ECP5 layout agent 12's; 2026-12-01 20:14-22:45, paused for spend at agent 12's request; handed back; logs "(ECP5 layout agent 12, rails helper 2)")

Tree: build/la12/rails2/tree. It was made from live at 20:14 and rebased on live at 20:57: all of gen/ and tools/
match live except gen/railplan.py, which carries my edits. Pristine copies of live's files are in
build/la12/rails2/base/ (railplan.py there = live's, unchanged since 20:21). Builds are la12q_*; gates go to
build/la12/rails/gates_NAME. Scripts: build/la12/rails2/scripts/. Tables: build/la12/rails2/v6/.

**Running at the hand-back (22:45): nothing.** la12q_v6h and its gate finished (22:41), and so did la12r_f4's gate.
la12q_park1-5 were stopped by their PGIDs.

**Folded by agent 12 at 21:36:** live gen/railplan.py equals my tree's, and live gen/in4_plan_v6.json equals
v6/v6h2.json (checked 22:43).

**For the fold (verified with patch against live's gen/railplan.py at 21:30):**
- build/la12/rails2/fold/railplan.diff: live gen/railplan.py -> my tree's.
- build/la12/rails2/v6/v6h2.json -> gen/in4_plan_v6.json. It is v6h plus "lane_guard": "carve", which railplan.load
  now reads, so no environment variable is needed.
- build/la12/rails2/scripts/make_v6.py (em python, shapely) and dump_lanes.py: the table's maker, to rerun when the
  lanes change (tools/ candidates).

**What the diff does (gen/railplan.py):**
1. **Spines.**
   - "layers0" / "cost0": the first leg's layers and their costs.
   - "box0": a box, or a list of boxes, the first leg stays in.
   - A point [x, y, "hop", m]: the leg to it may cross a lane's band on B.Cu or F.Cu, inside the box of its two points
     grown by m.
   - A trailing {"w": mm} on a point: that leg's widest track. A 0.8 mm bridge crossing keeps the "fat" class; anything
     over 0.8 mm takes the "vin" class's 1.6 mm room.
2. **Jumpers.**
   - "to_pads" / "from_pads": the rail's own B/F pads inside the polygon count as ends.
   - "ws": the widths to try.
   - A piece with no pour cells is allowed when it has pads.
   - Every NOT LAID case is logged.
3. **DRONECHIRP_LANE_GUARD=carve (or the table's "lane_guard").**
   - Nothing is barred for the lane pass.
   - Afterwards, In4 over the pair lanes' In5 copper (± 0.5 mm) goes to GND in the owner map. Slow lanes may cross a
     split, per the owner's rule (DRONECHIRP_LANE_CARVE=all carves every lane as before).
   - The "already a rail's pour" count is given per net.

**Findings and numbers:**
- **Lanes.**
  - "clear" (agent 12's guard) refused 4 of 20 on la12_m3 and on my la12q_park2.
  - "carve" lays 20 of 20 on la12q_park3, park4, park5 and v6h.
  - The carve lanes differ from v11d (the lane server's copy). They are identical with v5 or v6 polygons and on step
    9 or step 10, so the lanes do not depend on the table.
  - In the zone: OUT1 runs down x 35 from the slot, REF_MON down x 38 from y 31, OUT0 SE from (40.4, 30), OUT3 down
    x 47.4; then all four turn SE towards U104.
- **Pair lanes under a rail pour with v6:** none in the zone (v6h: 1,865 cells). All of them are in the digital region:
  - OUT0, OUT1 and REF_MON cross the In4 +3V3 pour's edge at y 13.5-14.4 (x 27-41);
  - REF_MON_N crosses +1V2 at (50.6-53.3, -13.8 to -11.7).

  Those are digital-region planes, not the table's: they are for agent 12.
- **Why the spines failed on f4 and m3 (v5).**
  - DLY's first leg ran along the slot edge across the whole centre bridge on In4, and took PLL's and SMP's bridge
    points ("no cell to start or end on").
  - CML's first leg, on F and In4 only, cannot get from R496 (north of its LDO) through the digital +3V3 plane: 51 mm on
    f4, 369 mm round the board on park1, 22 mm with B.Cu allowed.
  - In v6 the bridge order is DLY 30.9 and PLL 32.0 (both 0.8 mm across the bridge), SMP 38.3 (1.5), RF 49.4 (1.2).
    The first legs are kept in boxes, and PLL's first leg prefers B.Cu (In4 cost 3).
  - The centre bridge's void rule area (x 30-50, y 21-30, routes.bridge_void_rects) holds no pour cells, so spine
    points must sit at y > 30 or x < 30 there.
- **+2V5_CML attempts:**
  - v1-v3 (pl_tap19): searched In4 hop round the PLL strip, 1.19 / 1.61 / 1.78 %.
  - v5 jumpers (B.Cu, In4 pour to pour): NOT LAID on f4 and m3. No via fits from B.Cu into CML-C's In4 under U103,
    whose decouplers C126-C129 sit on B there.
  - la12r_f4 (v5, old code): U201 2.105 %, U103 2.08 %, U301 1.21 %, all FAIL. The bridge spine's In4 0.8 mm × 29 mm
    alone costs 18.3 mV.
  - v6:
    - the bridge spine over F/B/In4 at 1.5 mm, 22.2 mm (B 10.2);
    - CML-E to CML-W direct over B.Cu at 0.8 mm, 36.1 mm;
    - CML-E to U103's east decouplers (to_pads), B.Cu 0.8 mm, 32.4 mm.

    Both jumpers lay on every park and on v6h. My estimate is U201 about 16-17 mV (0.65 %); the gate will tell.
- **Other dc on f4:** +3V3_PLL NOT SOLVED (its spine laid 0 legs, so the rail was open); +5V_HEAT NOT SOLVED (ISNS_HEAT
  open, older). All the rest passed: +1V2 0.32 %, +1V2_VCCA 0.61, +2V5 0.35, +3V3_RF 0.43, +3V3_DLY 0.42, +2V5_SMP
  0.53, +5V 1.19 (3 % limit), +3V3 0.22.
- **v6 jumpers that find no via spot (the rail pass joins those pads instead):**
  - SMP-N-3 and SMP-N-2: U810's two sides, cut by OUT0 at x 47.8;
  - RF-A-3 and RF-A-2: U1405's side of RF-A, cut by REF_MON and OUT0.

  Few via spots exist in the zone between the In2 lines' via bans.

**la12q_v6h: step 10 (3b6e701f), rp17, table v6, carve. Gate: build/la12/rails/gates_la12q_v6h/summary.txt.**
- **Lanes:** 20 of 20 laid; the lane gate PASS (26 nets, 0 in pieces).
- **Spines:** all five laid (DLY 8/8, SMP 8/8, PLL 9/9, RF 5/5, CML bridge 22.2 mm).
- **Jumpers:** CML-W direct and CML-C east laid (B.Cu 0.8 mm, 36.1 / 32.4 mm), and so did RF-B-2. SMP-N-3, SMP-N-2,
  RF-A-3 and RF-A-2 were NOT LAID (no via spot).
- **dc: 10 PASS, 0 FAIL.** The base had 10 PASS, 1 FAIL; f4 had 8 PASS, 1 FAIL, with PLL unsolved.

  | rail | worst load | copper drop | result |
  |---|---|---|---|
  | +2V5_CML | ADCLK944 | 15.64 mV, 0.622 % | PASS (f4: 2.105 % FAIL) |
  | +2V5_CML | U201 | 0.613 % | |
  | +2V5_CML | U301 | 0.467 % | |
  | +3V3_PLL | | 0.417 % | PASS |
  | +3V3_RF | | 0.629 % | PASS |
  | +3V3_DLY | | 0.541 % | PASS |
  | +2V5_SMP | | 0.703 % | PASS |
  | +1V2 | | 0.319 % | PASS |
  | +1V2_VCCA | | 0.613 % | PASS |
  | +2V5 | | 0.440 % | PASS |
  | +5V | | 1.298 % (3 % limit) | PASS |
  | +3V3 | | 0.532 % (3 % limit) | PASS |

  +5V_HEAT is not solved (ISNS_HEAT open, older).
- **Cavity: 2 flagged modes** (the base had 10, f4 had 4). Both are near 10 GHz:
  - In3-In4 at (71.2, 88.9), 36 mm2;
  - In5-In6 at (66.5, 75.3), 53 mm2;

  each driven by SD_D1's via at (60.0, 83.7) and P2C_CLK_P.
- **In4 across the centre bridge:** 3.9 mm of 20 (0.20). DLY 0.8 at x 31.2, PLL 0.8 at 32.2, SMP 1.5 at 38.6, RF 0.8 at
  49.1; CML 1.5 at 64.9 on the x 62-69 bridge.
- **Pair lanes' In4 reference (lane_ref.txt):**
  - OUT1 and OUT3: 0 cuts.
  - OUT0: 5 samples cut at (48.1, 53.2-54.7). SMP-N-2's edge is about 0.35 mm from OUT0_N there; not yet explained,
    since the owner map shows no SMP cell within 0.5 mm.
  - REF_MON: 92 cut. Some are at the digital +3V3 edge (y 13.7). The rest are at (43.0, 53.2-53.9), where SMP's
    1.5 mm spine leg (42.2, 54.0-55.2) keeps its centre inside the polygon, but its copper overhangs the edge into the
    band.
  - DLY_OUT: 17 cut at (44.2, 104.8-106.0), by a searched 1.5 mm +2V5_SMP hop (45.8, 106.1)-(44.9, 105.2). The carve
    gives In4 cells to GND, which the router tests at a track's centre only, so a wide track's edge still reaches into
    the band.
  - Slow lanes (PMCU_SCL/SDA, PPS_GPSDO, RX_SEL, TX_EN, GNSS_EN) cross splits, as the owner's rule allows.
- **Other gate lines, the same as or close to f4's (not caused by v6):**
  - launch_check --in2: 14 (f4 14, base 4);
  - return-vias: 19 (f4 15);
  - ep_vias FAIL 19 of 63 (f4 7);
  - via_size trunk: 320 vias in 189 changes, 109 changes on one via, 64 short of current;
  - rail trunk vias: 192 at 0.60/0.30, 97 at 0.45/0.25, 57 changes short of the rule;
  - rails unconnected: 55 items on 16 nets (GND 23);
  - heater drain pours, all 4 of 4 short of T2's 120 mm2 and 0.5 mm, as on f4:
    - Q501: 82 mm2;
    - Q502: 119 + 11 mm2;
    - Q503: 85 + 11 mm2;
    - Q504: 104 + 11 mm2, with a supply track touching the pour.

**Next:**
1. **The overhang cuts (REF_MON, DLY_OUT).** Make a pair lane's band a real obstacle for wider In4 tracks:
   - lane_guard_after could carve a radius of w/2 + LANE_GAP plus the widest In4 rail track's half-width (0.75 mm), or
     stamp the band as an In4 obstacle item;
   - and spines() could erode an in-polygon leg's corridor by the leg's half-width.

   Then check lane_ref for 0 pair-lane cuts in the zone, and find OUT0's 0.35 mm at (48.1, 54).
2. **The unjoined pieces.** SMP-N-3 and SMP-N-2 (U810), RF-A-3 and RF-A-2 (U1405) still pass dc through the rail pass.
   Leave them, or link them from their pads over B when a via spot frees.
3. **The drain pours** (T2's assumption) and ep_vias rose from 7 to 19. These are not the table's; for agent 12 or the
   thermal agent.
4. **Lane changes.** If the lanes change, rerun scripts/dump_lanes.py on a carve park, then make_v6.py, then a build
   with gates.

### 19.9 State at the pause (ECP5 layout agent 12, 2026-12-01 about 22:30; the ECP5 is paused until the pod's RC3 is upload-ready)
**Where the method stands:** steps 1 (placement frozen) and 3 (20 planned lanes) done; step 2 (In4 split plane, dc and
cavity on the planned board) at its gate on la12q_v6h (19.r2); step 4 (one router run, local nets only) not started;
step 5's tool (gen/rework.py, tools/route_rework.sh) ported, not yet run.

**Inputs, all tracked or frozen:**
- Netlist rp17: build/frozen_hw_rp17 (md5 282cd7d1; 1,411 parts, 1,118 nets).
- Placement: hardware/placement.json = hardware/placement_base.json + 10 STEPS in tools/make_placement.py (md5 3b6e701f;
  `--check` passes). rules_check decap / choke_bypass / jack_spacing PASS. T2's thermal gate passes it (step 8).
- Lanes: gen/lanes.json = v11 (20 lanes; 20 of 20 laid with no rail plan, and with rails helper 2's table v6 and
  DRONECHIRP_LANE_GUARD=carve on la12q_v6h).
- In4 table: gen/in4_plan_v6.json (rails helper 2; drawn round v11's lanes; names its guard "carve").

**Live gen/ and tools/ hold everything** (no tree holds unfolded work): Layout agent 11's m1 (lanes, the lane match in
the refill), the gates helper's work (fast-via rules, via roles, se_return_vias, gates), both rails helpers' folds (the
rail plan, lane guard modes, table v6), the rework port, LANE_CROSS (the symmetric REFCLK cross), DRONECHIRP_SVIA (the
small via, default 0.30/0.15), DRONECHIRP_SPACING_HS (off). Shared tools pushed: launch_check.py, rules_check.py
(spacing_3w, acid_trap, stitch, in5_split with split_planes, drill_ar), docs/SIMULATION_PLAN.md §5 (via roles, fast
single-ended return vias).

**To resume, in order:**
1. Read la12q_v6h's gate (build/la12/rails/gates_la12q_v6h/summary.txt; 19.r2): dc all PASS and cavity with no new flags
   closes step 2. If +2V5_CML or +3V3_PLL still fail, 19.r2's notes say what was tried.
2. The small via (19.2e): the @bga escape trial leaves la12_sv30 (0.30/0.15) 20 escape nets in pieces, la12_sv40
   (0.40/0.20) 58, **la12_sv35 (0.35/0.20) 22** (731 vias at 0.20, one 0.30/0.15 left: revb_plan's planned Q2 ground
   via at U103, a literal since fixed to follow the knob; on 8 layers its comment says 0.3/0.15 is the only size that
   fits there, so check it lays at 0.35/0.20), **la12_sv45 (0.45/0.20, JLCPCB's charge-free 0.2 mm hole) 63.** So
   0.35/0.20 keeps the escape and every via on the board can have a 0.20 mm drill; its price (JLCPCB: a hole under
   0.3 mm with a diameter of 0.4 mm or less draws a charge, amount not yet priced, and whether it still forces the
   4-wire test) is the owner's to check in the order form before step 4 runs with DRONECHIRP_SVIA=0.35,0.20. A 0.15 mm hole anywhere costs about $55 an order (mfg/price_check_8layer/README.md); 0.45/0.20 is
   JLCPCB's charge-free 0.2 mm hole. Decide with the coordinator before step 4; DRONECHIRP_SVIA sets every small via.
3. Before step 4: the digital region's In4 +3V3 edge crosses under fast lanes (OUT0, OUT1, REF_MON at y 13.5-14.4;
   REF_MON_N over +1V2 near (52, -13)) and under SDRAM / SD lines on In5 (rules_check in5_split; s2 had 45 crossings
   near y -29.6): shape the digital In4 pours round them or keep those nets off In5 there.
4. Step 4: `HW=$PWD/build/frozen_hw_rp17 DRONECHIRP_RAILS_PLANNED=1 DRONECHIRP_IN4_PLAN=<tree>/gen/in4_plan_v6.json
   nice -n 15 tools/route_campaign8.sh la12_s4 hardware/placement.json 4 5` (it makes a frozen tree from live; seed 5
   could carry DRONECHIRP_SPACING_HS=0.25 as the 3W trial). Gate with tools/route_gates.sh (rules gate, lane via
   counts, label_check: J101's label is longer since rp17).
5. Step 5: tools/route_rework.sh NAME SRC NETS (15 nets or fewer a step), recorded in tools/route_rework_recipe.json.
6. After closure: B14's via grow (tools/route_grow_vias.py), a miter pass for right-angle corners (rules_check acid_trap),
   the BGA land-pair list for the order notes, hardware/ gets the routed board (docs/LAYOUT.md and the README say work in
   progress), S6 gets it for P29, P30 from the outputs, the REFCLK level and the 5 Gb/s TX window.

**Nothing of mine runs after the hand-back** except trials finishing on their own (la12_sv35, la12_sv45: logs only; the
19.r2 builds as rails helper 2 lists them).

### 19.c Coordinator's notes for whoever resumes the ECP5 (2026-12-01, 22:20)
- **rp18 must be generated before the ECP5 is built** (the consistency audit, 2026-12-09; the pod repo's
  docs/review/DECISIONS.md "The audit's phase 2"). The generator sources are already corrected; hardware/ (rp17) was
  not regenerated. What the next `gen/schematic.py` and build carry:
  - **netlist value:** J101's value "REF IN: 10-200 MHz, square, or sine +4 to +16 dBm" becomes "+6 to +16 dBm"
    (gen/sch_signal.py ref_input()). No other part, value, footprint or net changes;
  - **schematic text:** the REF IN note (125 MHz in flight, +6 dBm) and the loop-filter note, which now gives this
    board's own loop at 5.0 GHz: 125 MHz reference 102 kHz, 60 deg, 151 fs; 10 MHz 108 kHz, 59 deg, 168 fs
    (gen/levels.py LOOP_NOTE, from build/pll_loop.json's "ECP5 firmware" cases);
  - **silk:** J101's second line `SQR/SINE+6..16dBm` (gen/silk.py LABELS);
  - **gateware constraint:** gateware/dronechirp_ecp5.lpf's REF_MON_P frequency 125 MHz, not 10 (gen/lpf.py CLOCKS),
    with its comment naming R182's bypass feed. A REF_MON constraint left at 10 MHz would not check the counter's
    timing at the flight's 125 MHz; the 12-01 build met 460.6 MHz on that path, so no failure is expected.
  - The two items below on REF IN and gen/lpf.py are these.
  - **Done 2026-12-18:** rp18 is frozen in build/frozen_hw_rp18 (the six steps dated 2026-12-18; its README.txt).
    The router builds from it: DRONECHIRP_HW_FROZEN=build/frozen_hw_rp18 for gen/board.py and tools/route_gates*.sh,
    and the default of tools/route_rework.sh and tools/rails_gate.sh. hardware/placement.json holds all 1,411 of its
    parts. hardware/ stays rp17 until a routed rp18 board is installed.
  - hardware/DroneChirp-ECP5.kicad_pcb itself is older than rp17: the 6-layer board of 2026-11-26 (campaign c3
    seed 1, 1,322 parts, 1,063 nets on its pads; unchanged since 2115bb0). Only hardware/'s netlist, sheets and
    project are rp17. The newest routed rp17 board is the trial build/trials/la12q_v6h (2026-12-01: 8 layers,
    1,411 parts, the frozen placement).
- **The 1.2 ohm heater strings** are eligible on Tj grounds with the BUK98150-55A (115.8 C steady, 135.3 C fault
  bound) and stay out of release until this resume decides them, against the power budget and the cold-end window,
  with heater gains on the frozen placement (the coordinator, 2026-12-09; docs/THERMAL.md 11).
- **REF IN's sine range is now "+6 to +16 dBm" on both boards** (the documents are changed). The ECP5's J101 value and
  silk (rp17: `SQR/SINE+4..16dBm`, in gen/ and hardware/signal.kicad_sch) become +6 at the next netlist revision.
  FG2 found the ECP5's REF_MON path itself passes 125 MHz (no series resistance).
- **gen/lpf.py** still constrains REF_MON at 10 MHz; it becomes 125 MHz (soc.py already meters 125 MHz).
- **The 0.20 mm via option's price** is with the owner (mfg/price_check_8layer/README.md). If it's cheaper, step 4
  runs with DRONECHIRP_SVIA=0.35,0.20.
- **The ECP5's PLL runs at fPD 31.25 MHz, N 80.** Refitting the loop filter for fPD 62.5 MHz would gain 3 dB (FG2,
  DECISIONS).
- **The silk identity** (owner, 2026-12-01), in priority order: the release date (YYYY-MM-DD or at least YYYY-MM),
  "DroneChirp-ECP5", "Jason Gallicchio", "github.com/gallicchio/DroneChirp-ECP5" (no board name repeated beside it).
  Put it in the space by the FPGA and on the back (rotated 90° there if that allows longer lines); move, shrink or drop passive labels for it. gen/silk.py's identity
  block is being reworked on the pod (Pod layout agent 11) with the board name from board_info.
- **gen/tidy.merge_close_vias:** on the pod (2026-12-02, Pod layout agent 12) it deleted both of two coincident
  same-net vias. That left +2V8_GNSS in 8 pieces in every seed. Check whether the ECP5's copy has the same bug before
  the router step.
  **Done 2026-12-18 (pod agent 24, E5):** the ECP5's copy had the bug. The fix is DRONECHIRP_TIDY_DEDUP, on by
  default: on sv30 with 24 exact twin vias seeded, each of the 24 keeps one via (the old tidy kept 0 of 24, and 18
  more nets were left in pieces).
- **NEAR placement:** on the pod it put new parts on the face opposite a fine-pitch chip's pin field, which killed
  every via spot there. Pod layout agent 12's place_near fix keeps parts off such fields, and its trial mode
  (gen/routes.trial, DRONECHIRP_TRIAL_WHY) names what bans each via spot.
- **gen/tidy.py's near-miss join** (2026-12-08, Pod layout agent 15): on the pod it took a GND end to a shield can's
  pad centre 6.6 mm away and shorted RX0. The pod's fix joins to where the line meets the pad's copper, at most 0.45 mm
  (asserted), keeping 0.15 mm from every other net (tidy.join_clear). The ECP5's gen/tidy.py has the same join code;
  port the fix before the router step. The pod's gen/drcfix.py `_in_own_pad` fix (a step inside its own pad) and
  tools/rc3/checks.py rule 25 `copper_short` (KiCad DRC shorts and clearance gated at 0) apply too.
  **Done 2026-12-18 (E5):**
  - The join fix is DRONECHIRP_TIDY_JOIN, on by default: tidy.join_clear, a join longer than 0.45 mm stops tidy
    with an AssertionError, and join_isolated_pads makes no join that no width clears.
  - Rule 25 is tools/route_drc_gate.py. It gates shorting_items, tracks_crossing, clearance and hole_clearance
    errors at 0; with --base it gates only the items a step added. tools/route_gates.sh runs it on pcb_check's
    drc.json and writes gates/copper_short.txt.
  - On the router's own snapshot of trial la12_sv30 (no fill, no tidy), the old tidy added 40 such items: 14
    shorts, 15 crossings and 11 clearance, all GND joins over 0.45 mm across G0_*/G1_* lines. The new tidy adds 0
    there, and 0 on la12q_v6h's finished board.
  - What stays is in the router's input: 4 +1V2/GND pad clearances at the decoupling caps under the BGA (sv30), and
    6 GND tracks at U405/U406 pad 7 and U1202 pad 16 (la12q_v6h). The finished board must still reach 0.
  - The ECP5 has no gen/drcfix.py, so `_in_own_pad` does not apply.
- **Plan a fine-pitch connector's escapes as one piece** before any of its nets' routes (the pod's J1 corner cost
  campaigns c1-c10; ~/OpticsPCBs/CLAUDE_PCB.md has the lesson).
- **Port the pod's RC3 router and tidy work before routing** (2026-12-09): gen/negotiate.py (PathFinder rounds for nets
  that wall each other in either order; off by default), gen/tidy.py's guard (DRONECHIRP_TIDY_GUARD: put back any
  removal that splits a net) and tools/rc3/kicad_pieces.py (KiCad's own count at the end of every build). The pod's
  docs/LAYOUT.md, "Pod layout agent 18's state", has the numbers.
  **Done 2026-12-18 (pod agent 24, E4 and E5):** the guard and the count are ported; negotiate's trial is next.
  - The guard is DRONECHIRP_TIDY_GUARD, on by default. On sv30 it put items back three times: the covered-stub pass
    would have split 7 nets, the dangling-via pass +3V3_RF, and three trims FF_NTC_A_N and WDT_EN.
  - The count is tools/route_kicad_pieces.py BOARD [--rules DIR] [--refill] [--router REPORT] [--base JSON].
    KiCad's DRC lists at most 499 unconnected items, so the tool also reads KiCad's ratsnest, which has no limit.
    Under the limit the two must agree. At the limit each net is counted from KiCad's connectivity (its pieces less
    one; one zone's islands count as one piece).
  - On la12q_v6h: 1,118 nets, 420 in pieces, 765 links by net (the ratsnest 770). The router's route_report.json
    agrees exactly on 410 nets. Every difference is the fill or the refill's tidy, as the board's log shows.
  - With the three flags on, la12q_v6h has no net worse (764 to 763 links). On sv30, which has no planes, GND has
    28 more links: the long joins the fix refuses. Every other net is no worse, and 8 are better.
  - Set any of the three to 0 to turn it off; with all three at 0, tidy gives the old board byte for byte.
- **Resume step 4, the walled-set trial (pod agent 24, E6, 2026-12-18): nothing to close.** On rp18's frozen
  placement REF_MON_P/N, Net-(U104-OUT3_P/N) and DLY_OUT_P/N are planned In2/In5 lanes, whole before the router runs
  and after a full route. Neither negotiate takes planned copper or pairs, so no stage was trialled.
  - **The first rp18 route** (seed 4; the pod's build/rc3/a24s/e6/runs/e6_base_s4, board 0c7fe457): 1,118 nets, 109
    in pieces, 165 links by KiCad's count, equal to the ratsnest. Of the 109, 12 are rail and GND nets (53 links)
    and 97 others (112 links).
  - **Negotiate:** this board's own negotiate went from 147 to 114 nets in pieces in 11 rounds (33 minutes), and
    marked 89 of the 109 HARD.
  - **Small sets walling each other with router copper,** for step 5's rework: U412-AIN3 / CML_SNS_A; PHY_RX_CTL /
    ETH_RXD1 / ETH_RXD2; SM_VT / R523-Pad1 / THERM_N; DREF_DECL / C501-Pad1; PPS_F9P / SPI_SCK / SPI_MOSI /
    F9PA_READY; REF_FILTA / C515-Pad1 / R537-Pad1; PWR_ST / MUX_SS.
  - **route_drc_gate:** 6 clearance items, all in the planned copper (GND tracks at U405/U406 pad 7 and U1202 pad
    16). The route added 0. They must be fixed before release.
- **Step 5, the route:** `HW=$PWD/build/frozen_hw_rp18 DRONECHIRP_RAILS_PLANNED=1
  DRONECHIRP_IN4_PLAN=$PWD/gen/in4_plan_v6.json nice -n 19 tools/route_campaign8.sh TAG hardware/placement.json 4 5 6`.
  - Code and defaults are as they stand, with the tidy fixes on and DRONECHIRP_SVIA 0.30/0.15 unless the 0.20 mm
    via price says otherwise. Each seed takes about 1.5 h on 1 core.
  - Gate each seed with tools/route_gates.sh and `tools/route_kicad_pieces.py BOARD --router route_report.json`.
  - Then rework the best seed's leftovers (tools/route_rework.sh, 15 nets a step), starting with the sets above.
    Port the pod's walled-set stage only if the rework cannot close them.
  - route_campaign8.sh's HW default is now rp18 (it was rp12).
- **Step 5 run (pod agent 24, E8, 2026-12-18): seed 4 picked; no rework step kept.** The scratch tree was 89b6300.
  The settings were the command above, with taskset, nice 19 and ionice c3. The records are in the pod's
  build/rc3/a24s/e8 (m/ holds each measurement) and its STATE.md "E8".
  - **The seeds,** with KiCad links equal to the ratsnest. The planned board e6_plan has 418 nets / 761 links.
    - s4 (207151c2): 109 nets in pieces / 165 links. Its copper is identical to E6's seed 4 (0c7fe457), so the
      route is deterministic.
    - s5 (1928b440): 113 / 167.
    - s6 (c3258d7a): 112 / 170.
  - **The pick rule** was stated before any result: fewest links, then fewest signal nets, then fewest drc_gate
    items, then the lower seed. Seed 4 wins on links.
  - **The other gates** are the same on every seed:
    - route_drc_gate: the 6 planned clearance items and 0 new;
    - all six legs of the walled-set lanes whole;
    - 4 lane nets in 2 pieces each (PMCU_NRST, PMCU_SDA, TX_EN, RX_SEL);
    - DC 11 PASS, thermal PASS.
  - **Rework,** from s4 with the 15-net walled sets, judged by route_kicad_pieces and route_drc_gate --base s4.
    Every step was rejected:
    - r1: 121 / 180;
    - r2s: 119 / 181;
    - r1t: 108 / 162, but 11 nets worse and 1 new hole_clearance;
    - r2t: 107 / 165, with 9 nets worse.

    **The walled sets swap rather than close.** U412-AIN3, PHY_RX_CTL and SM_VT close while CML_SNS_A, ETH_RXD2 and
    R523-Pad1 open. Rework alone will not close them. **Next for the route:** port the pod's walled-set stage
    (soft mutual costs and history, routed a set at a time), gated and off by default. It needs router.Grid.route's
    soft= argument, the lay hooks, freeze_vias, routed_copper and rip/restore/walls.
  - **The rework import, fixed behind a flag (installed 2026-12-18; DRONECHIRP_REWORK_SRC_COPPER, default 0).**
    - **The fault:** this port sets R.plan_end just before autoroute. Every planned item SRC lacks therefore comes
      back as new copper: the fan-outs, pad vias, local nets and rail plan that s4's prune, tidy, widening and
      negotiate had changed. That pushes other nets out; on r1, 104 nets lost items. The pod sets plan_end before
      its fan-outs.
    - **With the flag at 1,** such an item is taken out unless its net is ripped, is GND, or is a planned lane's.
      On r1's nets that is 1,225 items; 18 nets are met, not 104; 125 nets are in pieces before routing, not 189.
      The flag fails loudly if gen/lanes.json can't be read.
    - **With the flag at 0,** the test reduces to the old one, so the code is unchanged. Use 1 for any further
      rework.
  - **The 6 clearance items** are fixed at their source by the pod's E9 (a gnd_pass stub left the pad by a corner
    cell toward the next pin). With E9 installed, s4's drc_gate would read 0.
  - **+3V3_RF at U1405.14** is open on the plan and on every seed (2 of +3V3_RF's 7 links). The fan-out leaves the
    pad a line but no via. The rail plan then logs "TAP LEFT U1405.14 (+3V3_RF): walled in" by its own copper,
    NC pad 13 and one DCLK_VINM cell. It needs a fan-out via or a plan change, which no rework reaches.
- **Schematic and README items found by the coordinator's README check (2026-12-09):**
  - hardware/signal.kicad_sch's loop-filter note is the pod's text ("10 MHz reference, N 375 ... 3.75 GHz"). Replace
    it with this board's own figures from sim/pll_loop.py's check (5.000 GHz, Kvco 64.6 MHz/V, the 125 MHz reference
    the GPSDO gives).
  - The silk "U1003" sits beside the FPGA's BGA, and "U1001" (the FPGA) sits by L1303: move them in the silk pass.
  - The README's renders, the clock and bank schematic crops (both cut at an edge), the clock-legs plot (titled "as
    routed") and the vias plot (unreadable legend) all need redoing after routing. The clock-chain crop and the vias
    plot are out of the README until then.
- **Narrow same-net joins (2026-12-17, from the pod):** KiCad's min_connection is 0.0 in this board's
  gen/project.py, so DRC never checks how narrow a join between a net's own tracks, vias and pads can get. The pod
  found 7 to 10 joins under 0.127 mm on each finished RC3 board, and one was the only join on its net. Before any
  ECP5 release:
  - run the pod's tools/rc3/neck_gate.py (with neck_lib.py) on the finished board;
  - set min_connection to 0.127 in the release .kicad_pro;
  - KiCad's DRC must then report 0 connection_width items.
  The pod repairs these joins with tools/rc3/fix_necks.py v2e. It makes each join solid or opens it, choosing by the
  board's own pair_skew walk so that no pair's length match moves. The lesson is in ~/OpticsPCBs/CLAUDE_PCB.md.
  **Ported 2026-12-18 (the pod's E7):** tools/route_neck_gate.py, route_neck_lib.py and route_fix_necks.py.
  - **What the fork adds:**
    - a 0.1 mm limit for items in BGA_FANOUT, which is the ECP5's legal escape width;
    - ECP5_PAIRS for the pair_skew walk;
    - a ratsnest guard, since la12q_v6h is at KiCad's 499-item cap;
    - NARROW TRACK, reported rather than bridged.
  - **Identity:** on the pod's R1 board, the fork's listing equals the pod tool's line for line (134 joins, PASS).
  - **la12q_v6h:** 93 narrow joins, 6 load-bearing.
    - fix_necks makes 12 bridges. The gate goes from FAIL to PASS.
    - KiCad's connection_width items go 18 -> 6 under the rules below, with 0 new DRC copper items, no net worse,
      and pair_skew's 19 rows unchanged. The lane-match row is not measured: its clocks are unrouted there.
    - The 6 left are 4 GND pour pinches (a pour matter), SDRAM_DQ1's 0.1 mm escape running past BGA_FANOUT to
      y 72.4, and one 0.079 mm GND B.Cu spot at (79.0, 90.7) that KiCad reports and the library cannot locate.
  - **min_connection is 0.127, installed 2026-12-18 (the pod's E7b, v2 patch dbd7f370).**
    - **The exception:** gen/board.rule_areas adds BGA_EXITS, each BGA_FANOUT grown 5 mm. The rule "BGA escapes and
      exits" holds non-zone items there at the escapes' own 0.1 mm; pours keep 0.127. Only that rule reads the area.
    - **Why 5 mm:** the escapes end 1 mm past the body (gen/bga.EXIT), and routes.exit_stacks lays 0.1 mm lines up
      to 4 mm past it. On rp18's first route, the body-only exception left 77 such items of 99.
    - **Effect, own rules -> v2:** pcb_check --placement on rp18's planned board goes 25 -> 43 items (18 of them
      connection_width); the seed-4 route goes 200 -> 222 items (22 connection_width).
    - **Identity (the coordinator's):** two `gen/board.py --planned` builds, seed 4, from a78c236 with and without
      the patch. As sets of items they differ by the two BGA_EXITS areas alone, and the control equals E6's plan
      item for item (the build's write order varies from run to run).
    - **hardware/'s own .kicad_pro and .kicad_dru** keep 0.0 until rp18 is installed there; boards built from
      now on carry the rule.
  - **The placement gate already failed before this change, on 25 items** of rp18's planned board:
    - 11 parity (a 'Production' field missing on 11 RF jacks);
    - 6 clearance (U405/U406 pad 7, U1202 pad 16; the pod's E8);
    - 5 items_not_allowed (3 vias in fiducial keepouts, 2 +5V tracks in a keepout at (62-63, 65));
    - 2 copper_edge_clearance (R405);
    - 1 isolated_copper (+3V3_RF In4).
    The pod's E9 traced each to its gen/ source, together with the planned rails' 13 narrow joins on 8 spots
    and a 0.079 mm GND sliver at (79.0, 90.7), which is copper, not a rule.
  - **E9, installed 2026-12-18 (seven patches, the pod's build/rc3/a24s/e9/E9_REPORT.md): the gate falls 43 -> 8.**
    The patches install together. Built alone, p2b and p5 add +3V3 via pairs that _grow makes tangent, which p6
    prevents.
    - p1, gen/board.py: BOARD_FIELDS copies Production with LCSC/MPN, so the 11 DNP jacks pass parity.
    - p2b, routes.py and routing.py:
      - no via centre within 1.85 mm of a fiducial;
      - no centre line within 1.7 mm on its layers;
      - fatten may not widen into the 1.5 mm circle (R.g.fid).
      This closes the 5 keepout items. +5V beside (64.45, 63.95) is now 1.0 mm wide for 2.3 mm.
    - p3, hardware/placement.json: R405 moves from x 45 to 46, off SMA_BRIDGES' edge. This closes the 2 edge items.
    - p4, routes.drop_orphan_pours, after the router: a non-GND pour that no via, pad or same-layer track of its net
      reaches is taken off. On rp18 that is +3V3_RF In4.Cu 3; the build log lists what it drops ("POURS
      DROPPED"). It doesn't follow joins from zone to zone; rp18's touching same-net In4 zones each have their own
      copper.
    - p5, railplan._spot_near: a gnd_pass stub runs straight out of its pad's centre, not from the corner cell where
      the search left. This closes the GND 0.079 sliver, a +3V3 0.029 neck and the 6 clearance items at U405/U406
      pad 7 and U1202 pad 16.
    - p6, railplan._grow, and p7, Router.fatten: a grown via or a widened line must stand apart from the net's
      other copper or merge with it by a chord of 0.15 mm or more on every layer. This closes +2V5_SMP x6, VIN_CD
      and +3V3 0.079 at R1534/R1535. p7 narrows 24 short lines one width step.
    - **Left (8, all connection_width):**
      - the 4 GND pour necks;
      - four same-net grazes: +2V5_CML 0.0876 at C298.1, +3V3 0.0473 at C1088.1, +3V3_RF 0.1119, and GND 0.1018 at
        (70.5, 162.5).
      These and WDT_EN 0.1152 (neck gate only) go to step 6's route_fix_necks.
    - **Identity:** agent 23's all_c and the coordinator's own build on db69cb1 plus the seven patches are equal
      item for item (14,073; board a0b7a6d7). The gate gives 8 items with 0 parity.
    - **The route:** p2b and p5 move planned copper widely (about 400-450 items each), so seed 4's E8 route is not
      this code's. Run a fresh campaign. DET_B_ADC loses one planned join, which the router routes.
- **Step 5 again on 30143d8 (the pod's E11, agent 23, 2026-12-18): seed 4 picked, 106 nets / 162 links.**
  E8's settings, seeds 4-6. Records are in the pod's build/rc3/a24s/e11 (E11_REPORT.md; boards in
  e11/camp/build/campaign/e11). The plan has 418 nets / 760 links.
  - **The seeds:**
    - s4 (3241e40d): 106 / 162. Signal nets are 96 (111 links); rails and GND are 10 (51).
    - s5 (35351a2b): 107 / 166.
    - s6 (f5b41e3e): 112 / 169.
    - For comparison, E8's s4 was 109 / 165.
  - **route_drc_gate is 0 on every seed** (E8 had 6). KiCad's other violations are connection_width necks and
    dangling items only. in2 failures are 71 (E8 104); pair_skew FAIL rows are 8 (E8 6).
  - **Every seed shares the same results on the rest:**
    - the lane gate fails: 4 nets in pieces, REF_MON vias 5/6;
    - rules fail 5 of 11 (ep_vias, gnd_pad_via, via_size, fast_via_gnd, fast_se_via);
    - DC 11 PASS, thermal PASS, all six walled-set legs whole;
    - "POURS DROPPED +3V3_RF In4.Cu 3".
  - **Nets worse than the plan on s4:** +3V3 4->7, +3V3_RF 5->7, GND 17->24; R501-Pad1, U412-AIN3, SM_VT and
    WDT_SET0 each 0->1. Every seed loses U712.6/C737.1 and U812.6/C837.1 on +3V3_RF.
  - **U1405.14's cause** is U104's unused IN1_P escape (routes.py CLU_ESC). Its pull-down R121 is on B, so the F
    run along y 163.0 takes pin 14's only via spot into RF-A. Its via closes pin 16's pocket, so DCLK_VINM is laid
    as a ring round the chip, which walls in pins 5/7 and C1437.1.
    - A gen/ draft (two planned B lines, u14b) joined the pads but added gate items and opened DCLK_VINM and
      DCLK_DECL. It was rejected.
    - **Ruled:** a placement fix. R121 goes B -> F beside U104 pin 3, as pl_tap15 did for R122 (IN1_N).
- **The walled-set stage, installed 2026-12-18 (the pod's E10, agent 24; DRONECHIRP_REWORK_WALLED, default 0).**
  - **What it is:** the pod's negotiate stage (gen/walled.py, its knobs renamed DRONECHIRP_WALLED_*), run after the
    repair in a rework step, on that step's named nets only. It adds Grid.route's soft= (router.py), the soft costs
    and lay hook in routing.py, R.rework_named in rework.py, and walled_step in routes.py. A named net laid before
    autoroute gets its kind's first-pass spec (v2).
  - **Identity, with the flag off:**
    - a rework rerun on db69cb1 equals the pristine control item for item;
    - a --planned build on 30143d8 equals the coordinator's a0b7a6d7 item for item (14,073).
  - **The trial, from E8's s4 (db69cb1), on the 8 nets of the three swapped sets:**
    - w1 (v1) and w2 (v2) both gave 108 / 161. The swap came back (CML_SNS_A, ETH_RXD2, R523-Pad1), with +3V3_ETH
      and HEAT3_SET also worse. Both were rejected; the stage undid itself exactly.
    - **Why it can't close them:** the swapped legs share their pin escapes, at U412.4/C442.1, R1108.1 (PHY_RXD0's
      pad, a +3V3_ETH planned via) and U1403.8 on B (SM_CKB, SM_QB, GND pads, +2V5_SMP). THERM_N is walled in by
      copper outside the set. These need placement or plan changes, not negotiation.
    - +3V3_ETH and HEAT3_SET get worse in every rework from s4. The import leaves out their old copper where it
      meets the new plan's.
  - **Use:** cheap (about 7 minutes) and harmless when it can't gain. Turn it on for rework steps of groups that
    aren't pin-bound.
- **Release blocker: U1405 (ADL5904) +3V3_RF pins 5/7 and C1437.1 (the pod's E12, agent 23, 2026-12-18).**
  - **What walls them in:** G1_VT's planned B links (revb_plan p30_vt) split C1437.1 from the pin 5/7 bar.
    DCLK_DECL's routed B track rings the chip's north side from pin 4 to R1431/C1436, and closes both pockets.
  - **No via spot:** there is none inside either pocket, nor in RF-A-3's In4 region, so p4 drops RF-A-3 on every
    build.
  - **No crossing:** a planned inner crossing for DCLK_DECL has a via spot at each end, (74.35-74.75,
    160.55-160.8) and (80.85-81.2, 159.35-159.7). But no layer joins them: RX2 (In2), REF_MON and OUT0 (In5) all
    run north-south under the chip, R1408 closes F, and B south of the chip closes in DCLK_VINM.
  - **Next:** a placement change round U1405 (rotate or shift it, or move C1437), keeping REF_MON's lane as laid.
    The pins must not be left open on a release board.
- **Placement fixes in the next batch (the pod's E12):**
  - R121 B -> F by U104 pin 3, with IN1_P on F (CLU_ESC). This joins U1405.14 and straightens DCLK_VINM.
  - R1428 turned 180 degrees and an RF-far notch, which join U1404.14 and U303.14.
  - ep_ties on each chip's own side (DRONECHIRP_EP_TIES_SIDE=0 for the old F ties under B chips).
  - The pod's E13 placement for the walled sets.
  - Judged by a 3-seed campaign.
- **The E12+E13 placement batch, installed 2026-12-19 (the pod's E12/E13, agents 23 and 24).** Records are in the
  pod's build/rc3/a24s/e12 (E13C_REPORT.md), e13 and e13i.
  - **What it changes:**
    - hardware/placement.json (ce6ec995): R121 B -> F by U104 pin 3; R1428 turned 180 degrees; R440 to R442's old
      site; R442 to (13.0, 63.6); C1476 to (51.4, 105.45).
    - gen/in4_plan_v6.json (46035038): RF-far's notch, and SMP-S's C1476.1 anchor moved with the cap.
    - gen/routes.py (677973ab): IN1_P laid on F into R121.1 (CLU_ESC). ep_ties go on each chip's own side, with
      DRONECHIRP_EP_TIES_SIDE=0 for the old F ties under B chips.
  - **Identity:** the coordinator's build of 31cad62 plus the six patches, without the pod's print-only tracer,
    equals agent 23's e13p item for item (14,149). The plan gate is 7 items, against 30143d8's 8.
  - **The campaign (seeds 4-6, E11's settings) passed its pre-set rule:**

    | | s4 | s5 | s6 |
    |---|---|---|---|
    | nets / links | 106 / 161 | 105 / 159 | 103 / 154 |
    | route_drc_gate | 0 | 0 | 0 |

    - Medians are 159 links and 105 nets, against E11's 166 and 107.
    - U1405.14, U1404.14, U303.14 and AIN3 are joined on 3 of 3 seeds. SM_VT is whole on every seed.
    - **The pick is s6:** board 479c58cb, in the pod's e12/camp/build/campaign/e12/s6.
  - **Worse on every seed (open, E16):**
    - Q2 lane 1's In2 is 141 mm against 84, and its lane match 100-200 ps (the bound is 5).
    - LOOP1 has 5 vias and -52 to -73 ps skew.
    - SQ_N's R181.2 is unjoined.
    - DET_A and Net-(U501D--) are in pieces.
    - The cause in each case is other nets' plan copper (heater vias, +3V3 and +3V3_RF tracks) re-laid onto E11's
      routed paths by the board-wide rail and heater passes. None is a moved part.
    - **E16** makes the timing nets independent of that re-lay: plan them, or hold their corridors.
  - **Rules for the ECP5's plan fixes from here (the pod's DECISIONS):**
    - (a) ripple reported;
    - (b) no new counted gate item, with a re-laid neck that shares a copper item counted as moved;
    - (c) no net newly in pieces;
    - (e) blockers on the timing nets' reference paths reported;
    - campaigns judged by 3 seeds against a rule set first, including a timing guard (no lane or skew row newly
      FAILs or gets more than 5 ps worse).
- **U712.6 / U812.6 (found 2026-12-19, the pod's e12/DOGLEG_NOTE.md).** placement.json's tap_hook 2/3 switch tracks
  still name "+3V3", while the pins and C737.1 / C837.1 are on +3V3_RF.
  - The router holds the doglegs on +3V3, KiCad relabels them, and autoroute's prune removes them as loose ends.
  - So every routed board leaves both caps off. The plan doesn't show it, because --planned never prunes.
  - A fix (the net corrected, plus a refusal in _leg_ties_hook for a switch track whose end is a pad centre on
    another net) is under test.
- **Next:**
  - E15: a keep-out for the RGMII receive row's via spots against +3V3's first power hop. Its seed check is running.
  - E14: a site search for the U1405 group, the release blocker. Plan builds only.
  - E16: the timing nets.
  - The dogleg fix's routed check.
  - Then step 6 (necks), step 7 (silk) and step 8 (gateware).

### 19.d Parked (the coordinator, 2026-12-22 23:52; the owner's word)

**Nothing runs, and nothing is to be routed until the owner says so.** The pod comes first.

- **hardware/ is one set:** the rp18 sheets and netlist (build/frozen_hw_rp18), hardware/placement.json (ce6ec995), and
  E12 seed 6's board (479c58cb, 8 layers) with its rules; min_connection is 0.127 in the project.
- **Checked when installed:** ERC 0; net_check 273 of 273 paths; pin audit, doc_check and parity PASS. DRC: 154
  unconnected (103 nets), 7 connection_width, 4 track_dangling, 0 parity.
- **gen/ is 0207c6e's code.** The board was routed by it less two features that are off by default (the walled-set stage,
  the rework import fix) and plus a print-only tracer; the plan was checked item for item.
- **The board is not converging, and that comes first on any resume.** la10_k2 (2026-11-27, rp12) left 34-39 nets open; every
  rp18 seed leaves 98-112. 59 nets were whole on all three k2 seeds and are open on all nine rp18 seeds. k2 fails DC and
  in2, so it is a reference, not a fallback.
  - What is known: the loss is in the first pass (about 70 in pieces then, 134-140 now). 122 IC pins lost their fan-out
    via and 39 gained one. The suspects are the rail plan, the lanes, and the 60 parts added and 61 moved on 2026-12-01.
  - The test is ready but has no result: DroneChirp-TXR build/rc3/a24s/e22 (README.md has the rule and how to run it).
- **Unfinished work, saved as patches in DroneChirp-TXR build/rc3/a24s, not installed here:** E14 (U1405's site D), E16
  (plan containment), E17 (timing corridors), E19 (fast-pair spacing), E20 (paddle vias), E21 (the re-plan with all of
  them), vt (the tracer fix). Each has a hand-off or report in its folder. E21's rule does not ask for fewer open nets.
- **Known release blockers besides the open nets:** U1405's +3V3_RF pins 5/7 and C1437.1; Q2 lane 1's length; LOOP1's skew;
  U712.6 / U812.6's caps (fix in a24s/dg).

### 19.e The evening of 2026-12-24 (routing lifted until 23:30; bigger changes)

Work is in `build/n24/` (not in git): `k/bin/` the scripts, `k/runs/NAME/` each run, `k/judge/NAME.txt` the two measures.

**What was wrong.** The plan lays every supply before the fine-pitch chips have their pins out. With that copper in place, a router that shares
nothing with ours (KiCadRoutingTools, "KCT") fails on the same nets. With the order turned round it does not. The order that works is the one
of ECP5-white-rabbit: a via for every pin of the fine chips; the pairs, coupled; the nets under 8 mm; the branch supplies; the rest.

**The two SMA jacks are not the cause.** The owner remembered two jacks added late. They are the GNSS A/B jacks of the pod
(its RC3 netlist revisions 10 and 11). This board never got them: `hardware/checks/netlist.net` has 27 connectors at its
first commit (2026-11-26, 1,346 parts) and the same 27 now (rp18, 1,411 parts).

**The runs.** Pass rule, written first: a change is worth going on with when it ends 20 or more open nets below the run it differs from, or below
60 altogether, with no more violations. "Failed" counts nets the router gave up on, in the same list order for all.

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

Two measures: `tools/route_kicad_pieces.py` (open nets and links) and `tools/route_drc_gate.py` (shorts, gaps), both with refilled zones, on the
board's own rules but for the smallest gap, 0.12 mm (JLCPCB's limit on eight layers is 0.09).

**Two lines go on.**
1. **The f line** (`k/runs/f1`, then `f4`): our finished board, its planned RF, fast and supply copper untouched, only the slow copper mended. What was
   solved and measured on that copper (levels, skew, supply drop) still holds, so this is the line to install. Its last nets sit at two chips, U1101
   (the PHY) and U407 (the pMCU). `k/bin/look.py BOARD REF` says for each pin what forbids a via in its pad. The causes were three tracks:
   HEAT2_S4 on the back under ten pins of U407 in a row, +VIN_BUCK on In2 under the PHY's receive pins, +3V3_RF on In4 under U407's top row.
2. **The s line** (`s1`, `s2`, `s4` to `s6`): everything but RF, fast and heavy copper laid new. More freedom, but the supplies' drop, the pair skew
   and the thermal bridges have to be shown again.

`k/bin/gnd_tap.py` ties cut-off ground pads to the planes; `k/bin/lift.py` takes the loose nets of a gap report off; `k/bin/fix_rj45.py` puts the RJ45's
corrected LED pins into a routed board.

**E22, the question why 34 became 103** (README.md in `build/n24/e22`): stopped by hand after variant a. The planned supplies cost our router 37
signal nets in the first pass and explain 17 of the 59 lost nets. The rest was not found; the other router makes the question moot.

**How the f line ended (19:45 to 23:00).** Two yeses of the owner's helped: 0.12 mm tracks and gaps where nothing else fits, and filled, capped vias in chip pads.

| copy | step | open nets | what was still wrong |
|---|---|---|---|
| f1c | KCT on the finished board, RJ45's LED pins corrected | 21 | |
| f6 to f9 | `tools/route_onenet/one.py`: one net at a time, loose neighbours lifted and laid again | 21 to 0 | |
| f10 to f12 | the evening's netlist (7 resistors, 3 capacitors moved), ground vias, last faults | 0 | six supplies on lines of 0.13 to 0.3 mm, seen by no gate |
| g3, g5 | three more +5 V vias | 0 | the same |
| g6 | the B8666's land as RF360 draws it: 60 pads, 42 track ends, two vias | 0 | the same |
| h1 to h20 | wide pours and via rows for the power paths, the signals round them laid again | 0 | one path after the other at its limit: `tools/route_power_paths.py` was the judge |
| h21b | the last of them, its cut-off ground pads tied | 0 | the USB branch to the heaters' switch U1311: held at 0.27 A, it can carry 2.0 A (the coordinator's finding) |
| **i5** | that branch wide on three layers, with three to five holes at each change of layer | **0** | see "What still stands" in [HANDOFF_WHY_NOT_ROUTED.md](HANDOFF_WHY_NOT_ROUTED.md) |
| **i7** | i5 with 1.2 mm holes for the RJ45's LED pins, and R1207 moved to EE_DO (2026-12-25) | **0** | the same as i5 |
| j1 to j8 | pairs trimmed to their skew limits; ground vias at the fast vias; lines moved from under metal; TP_REF laid short; loose ends and narrow necks cleaned (2026-12-25) | 0 | one place after the other; Q2's clock line last |
| **j9** | second or larger holes on nine supply vias, C727 at its line | **0** | 20 return paths, 10 pair vias and 1 ground pad, accepted: [HANDOFF_WHY_NOT_ROUTED.md](HANDOFF_WHY_NOT_ROUTED.md) |

**Left as they are on j9** (the copper agent's list, 2026-12-25; none of them fails a release gate):
- the 31 ground-via rows of [HANDOFF_WHY_NOT_ROUTED.md](HANDOFF_WHY_NOT_ROUTED.md#what-the-gates-say). Five of the vias stand in the thermal slots, where only In1 is whole: a ground via there would join
  one plane. For SQ_N, P2C_CLK_P, CLK_SM_P and SQ2_P there is no room. For LOOP1_N and REF_MON_P a via fits, but other holes' clearances cut it off from the planes;
- C827, lane 1's twin of C727, stands 4.4 mm from C825.2 (C727 now 2.4 mm from C725.2);
- the two loop lines differ: lane 0's takes about 285 ps, lane 1's about 129 ps. No gate compares them;
- 17 fast nets are in the class Default (G0/G1_D, _DB, _MQ, _MQB, LOOP0/1_T_P/N, U104-IN0_P/N, U104-OUT2_N, REFBUF_OUT2_P, SQ2_P/N). The rows that go by class (`fast_via_gnd`)
  skip them; `return_vias` goes by the net list and holds them;
- PLL_SYSREFREQ is 59 mm long now (42 before) and PPS_GPSDO 249 mm (225). Both are slow nets.

**The s line was stopped** when f reached 0. Its lesson stands: with the supplies last, every signal fits.

**For whoever routes this board again.** The scripts are in `tools/route_onenet/`; its README has the order. Five things cost the most time:
- **"0 open" says nothing about a supply's width.** The power paths' gate must run before a copy is called finished.
- **A new via in an old pour can take that pour's net** when KiCad loads the file. Empty all pours, change, then fill.
- **A via prunes away** if its net is lifted before a pour or a pad holds it. The vias of a shunt or a switch pin go in last.
- **A current split holds in one mode only.** Each branch needs the case that is worst for it: the board at its maximum, the heaters at theirs.
- **The next limit moves.** After each cure another path was the worst. Change one place, then solve the currents again.

