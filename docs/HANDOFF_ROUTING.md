# DroneChirp-ECP5: hand-off for the routing campaigns (2026-11-25, evening)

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
| Routing | One diagnostic campaign on an older placement: best seed leaves 178 nets in pieces (section 3) |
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
