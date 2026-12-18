# DroneChirp-ECP5: audit of docs/HANDOFF_ROUTING.md (Layout agent 11, 2026-12-01)

Every item that HANDOFF_ROUTING.md §1 to §17 (with the helpers' subsections) left open, deferred, "next", "todo",
"watch" or "your call", and where it stands today. A later section's claim was not taken as proof: each row was checked
against the code in gen/ and tools/, the netlist in hardware/checks/, or the current best board.

**What "today" was checked against:**
- the best board, build/campaign/la10_k2/s2/ (8 layers, pl_tap19 + build/frozen_hw_rp12), its log.txt, drc.json and
  gates/ (summary, in2, return_vias, gnss, pair_skew, dc, kinds);
- the three seeds' gates/kinds.json, for which nets are in pieces on all of them;
- the planned base build's gates, build/la10/gates_la10_p13/summary.txt;
- live gen/, tools/, gateware/ and hardware/checks/netlist.net (md5 1e1152ea = build/frozen_hw_rp12/netlist.net);
- tools run today: parity_check.py, net_check.py, doc_check.py, gateware/tools/lpf_compare.py.

**Status words:** CLOSED (with the evidence), SUPERSEDED (and by what), OPEN (and what closes it), OWNER (needs the
owner's decision or a person). "Not re-checked" means the row rests on the hand-off's own word.

## 0. The open list, in brief

**Counts:** 172 rows in §1 to §14 below: 73 closed, 13 superseded, 69 open or partly open, 7 that point at the six
owner items of 0.1, and 10 that are standing rules, someone else's, or not here yet. Several open rows are one job
seen from different sections (the 26 nets, the In2 gate, the release path), so the work list in 0.2 is shorter.

### 0.1 For the owner (6)

| id | what | why it needs you |
|---|---|---|
| O1 | **JLCPCB's cart for the 8-layer board** (docs/TO_FETCH.md, "8-layer scoping agent" item 1): price, build time, the JLC08161H-7628 template in the Layer Stackup dialog, and the units of its 330 / 55 fee | Only a person can read the order page. The 8-layer decision was made without it. STACK_8LAYER_PLAN.md puts the delta at +$20 to +$134 an order of 5 if the fee is CNY, about +$355-420 if it is USD |
| O2 | **Three shared files wait on your push:** docs/SIMULATION_PLAN.md and firmware/src/sensors.c (newer here), sim/pi/cases_pod.py (newer in the pod) | tools/parity_check.py FAILs on exactly these three today, and it is a release gate |
| O3 | **The repo's PCB is five days and one stack behind.** hardware/DroneChirp-ECP5.kicad_pcb is still campaign c3 seed 1 of 2026-11-26 00:12: 6 layers, older than the P26 parts, 101 nets in pieces. It was committed and pushed in that state | You said to freeze nothing yet. Installing la10_k2/s2 there is not a freeze, only the current state; say if you want it now or at the next campaign's result |
| O4 | **The pMCU or a small buffer nearer the centre bridge** (§10.4, recorded as an option, never done) | PMCU_NRST, PMCU_SCL, PMCU_SDA and PPS_GPSDO are in pieces on all three la10_k2 seeds, each out of search budget over 110-125 mm. I will try a planned corridor first (no part moves). If that fails, the fix is an IC move well over 0.3 mm |
| O5 | **Heater loops 1-2 reach their 2.5 W limit in prop wash on 8 layers** (THERMAL.md §11's table: "8.41 W, loops 1-2 held") | Every timing gate still passes (P1 5.73, P2f 2.38, P3 4.57, P4 1.23 ps), and the coordinator kept the 1.5 ohm strings because the 1.2 ohm ones put the pass device at 131 C. It is recorded as decided; it is listed here because the strategy review may reopen the zone |
| O6 | **The fork review X4 says "done" as of 2026-11-25** | PARITY.md asks for it "once before each board's release". Six days of pod fixes have been ported since (tune.py, pairs.py, gndfinal, sweep, launch_check). It needs a second pass before release; yours or the coordinator's to schedule |

### 0.1b The coordinator's answers (2026-12-01, about 17:00) and what closed the same day

- **O2 is closed:** the coordinator synced SIMULATION_PLAN.md, cases_pod.py and sensors.c (its message says at 17:40); both firmware suites
  pass. A shared-file push of mine that is refused goes to the coordinator.
- **O3:** install the best 8-layer board in hardware/ at the next campaign's result, with the page fix, and say in
  docs/LAYOUT.md and the README's status line that it is work in progress, with its count of nets in pieces. Not
  before.
- **O4:** the corridor first; the pMCU or buffer move comes back with its numbers only if the corridor fails.
- **O5:** stays decided unless the strategy review reopens the zone.
- **O6:** the fork review X4 is redone once, just before release (on the release path).
- **O1:** with the owner.
- **Added to the open list by name:** the In1-under-F check as a shared launch_check option (row 6-3), the MMCX
  production DNP group (row 6-9), the heater gains for the 8-layer layout (row 5-4).
- **N1 is closed (17:00):** tools/doc_check_config.py's ALERT_N row is gone, MON_SEL is read by net, an ADS7128 with
  ADDR open is 0x10, section 4.1's table is U1407's, a pMCU pin the table calls unused must be unconnected, and two
  rows follow the documents' new wording. README.md's two counts are corrected (151 signals, 1,400 parts). Run today:
  "58 claims in 5 documents, 307 matches, 0 stale". Behind the crash there had been 13 stale claims.
- **Row 17-5 is closed (S5, via the coordinator):** an In2 pair at 0.12 / 0.15 across a slot bridge, In1 the only
  plane, is 105.9 ohm, inside 100 ohm +-10 %; a 9 mm crossing reflects -25 dB to 5 GHz. Pairs cross at their normal
  width with no step, BRIDGE_FAST_F stays off, and the single-ended 50 ohm lines keep their 0.28 mm step.
- **N6, half closed (16:55):** the gate and campaign scripts are in tools/ now (route_gates.sh, route_campaign8.sh,
  route_tree.sh, route_kinds.py, route_bridge_copper.py, route_pieces.py, route_reantipad.py, route_via_spots.py,
  route_pour_frames.py, route_fpcmp.py, route_bridges_wb_r1.json; all under the manifest's forked "tools/route_*"
  rule). The router's defaults follow when the helpers' diffs are folded in.
- **N2's cause:** KiCad 10's pcbnew Python has no PAGE_INFO, so gen/board.py's call can never work. The pod's new
  tools/board_frame.py and tools/translate_board.py set the page on the file's text and take the sheet from
  gen/board_info.SHEET; this board follows them when they are pushed here.

### 0.2 Open, mine to close in job 2 (grouped; ids point at the tables below)

**Found today, not in any section:**
- **N1. tools/doc_check.py, a release gate, crashes.** `KeyError: 'ALERT_N'` at tools/doc_check_config.py:590. The
  rp10 netlist removed ALERT_N on 2026-11-27; every "doc_check 0 stale" written after that was not from a run that
  finished.
- **N2. The page size is never set.** gen/board.py's setup() asks for an A3 portrait page, the call throws, and every
  build log says "board: page size not set". Both the installed board and la10_k2/s2 say `(paper "A4")`, with the
  235.5 mm outline running off it.
- **N3. §17.1's "in pieces on every seed" list is short.** It names 16 nets. gates/kinds.json gives 26 on all three
  seeds. The ten it leaves out: VBUS, VBUS_S, ISNS_5V, SD_D0, PMCU_SDA, Net-(U104-OUT0_N), +3V3_DLY, +5V, GND (and
  Net-(U104-OUT3_N), which the brief has).
- **N4. --in2's 52 failures look like the pair's own antipads, not foreign vias.** Most failing points sit exactly
  w/2 + 3w (0.42 mm) from a 0.12 mm leg's centre, on In1 and In3 alike, at the legs' ends by U103. On 8 layers an
  F-to-In2 via holes In1 at 0.8 mm, and launch_check's own-via and partner-via exemptions were sized on 6 layers. To
  confirm before changing the router.
- **N5. Antipads below the floor: 10 on s2** (log line 1039; target 0), and the log's own count of fast vias with no
  joined ground via is 28 of 144.
- **N6. The kept router settings are still environment variables** (row 8-10), and the campaign and gate scripts live
  in git-ignored build/la10/. A bare `python3 gen/board.py` routes with none of them.

**Routing, to zero** (rows 1-1, 3-4, 3-19, 8-3, 8-4, 10-9, 15-10 to 15-13, 17-4 to 17-8): the 26 nets on every seed
- clock column: DLY_OUT_P/N, PMCU_NRST, PMCU_SCL, PMCU_SDA, PPS_GPSDO, DLY_D5, +2V5_CML, +2V5_SMP, +5V;
- GNSS strip: G1_INJN, G0_MQB, G1_TPR, +3V3, +3V3_RF;
- E face: HMUX_OV2, ISNS_HEAT, ETH_MDC, +3V3_DLY;
- FPGA S: Net-(U104-OUT0_N), Net-(U104-OUT3_N);
- power chain and USB: VBUS, VBUS_S, ISNS_5V;
- SD_D0; GND.
- On two seeds: +5V_HEAT_BUCK, DCLK_DECL, DET_A, EMMC_CMD, ISNS_3V3, ISNS_5V_BUCK, Net-(C101-Pad1), Net-(U501C--),
  REFBUF_SEL, TX_EN.

**Gates on the best board** (rows 1-2, 2-4, 3-10, 8-12 to 8-15, 13-5):
- DRC 76 items: 74 unconnected, 2 dangling In2 stubs (PMCU_SDA, EMMC_CMD);
- --in2 52 (and 4 on the planned board: Q2/Q2_N's planned In2 start, a "baseline" since §10.8 that was never fixed);
- --return-vias 28: 22 fast vias with no ground via within 1.0 mm, 6 whose ground via is not joined;
- --gnss-keepout 1: G0_D's via at placement (34.6, 51.7). That is the P30 tunnel's own inner via, which the gate's
  exemption no longer recognises on the routed board;
- pair_skew 7 rows: 6 with a leg in pieces, and injection lane 0 at -32.2 ps (P has 5.5 mm on In2, N none; limit 4);
- dc: +1V2_VCCA 1.362 %, +2V5 1.121 %, +3V3_DLY 1.048 %, +5V in pieces (and one 0.25 mm via carrying 2.91 A at
  (56.35, 70.05)); on the planned board +2V5_SMP 1.059 %.

**Release path** (rows 6-5 to 6-9, 15-20 to 15-24, 17-10 to 17-14): none started. The largest is §15.3: the final
board must build from git alone, and today the placement lineage (pl_tap6b to pl_tap20, each made from the one before
by a script in build/), the frozen netlist sets and the gate scripts are all in git-ignored build/.

## 1. §1 Where things stand

| id | § | item | status today |
|---|---|---|---|
| 1-1 | 1 | Routing: nets in pieces | **OPEN.** la10_k2/s2: 31 in pieces by the router, 34 nets with DRC gaps; 26 on all three seeds (N3) |
| 1-2 | 1 | DRC to 0, silk included | **OPEN.** s2: 76 items (2 violations: dangling In2 stubs of PMCU_SDA at (75.9, 103.6) and EMMC_CMD at (49.2, 89.7), 0.05-0.08 mm long; 74 unconnected). No clearance, hole, edge or silk item |
| 1-3 | 1 | As-laid rows | **OPEN.** Needs the final copper (docs/parity_status.json X3 "todo", P14 "wip") |
| 1-4 | 1 | Release | **OPEN.** Not started |
| 1-5 | 1, 3, 8.7, 11.4 | "The installed board" | **OWNER (O3).** hardware/DroneChirp-ECP5.kicad_pcb is c3 seed 1 (md5 6fbd6499, 6 layers) |

## 2. §2 Rules

| id | § | item | status today |
|---|---|---|---|
| 2-1 | 2 | Cores: at most 14, then 12 (§8.3) | SUPERSEDED by this agent's brief: about 12 for routing |
| 2-2 | 2 | The placement gate before a campaign | CLOSED for pl_tap19: la10_p13 `pcb_check --placement` 0 items |
| 2-3 | 2 | The In2 reference rule (In3's fill under every In2 50 ohm line; "if a line can't have it, recompute its width") | SUPERSEDED on 8 layers: In1 and In3 are planes, the lines are 0.17 mm, launch_check reads the board's own stack. The gate itself is OPEN (N4, row 3-10) |
| 2-4 | 2 | Release gate: ERC 0 | CLOSED: hardware/checks/erc.json of 2026-11-27 16:47, 0 violations |
| 2-5 | 2 | Release gate: net_check | CLOSED: run today, 1351 parts, 1101 nets, 212 of 212 paths, 0 problems |
| 2-6 | 2 | Release gate: doc_check | **OPEN (N1).** Crashes on ALERT_N |
| 2-7 | 2 | Release gate: parity_check | **OWNER (O2).** FAIL (3): the three files waiting on the owner. No unclassified file, no file in one repo only, harness connectors identical |
| 2-8 | 2 | Release gate: launch_check in gerber mode after make_release | **OPEN.** Waits for the release |

## 3. §3 Routing: the first campaign, the digital helper's ideas, "what to try next"

| id | § | item | status today |
|---|---|---|---|
| 3-1 | 3 | CLK+ about 1.2 mm longer than CLK- (U102 to U103): tune.py must meander it | CLOSED: s2 pair_skew "PLL RFoutA to ADCLK944 U103 CLK" 25.0 / 25.0 ps, +0.0 |
| 3-2 | 3 | CLK_SM runs 64-66 mm for a 39 mm span | SUPERSEDED: laid coupled by the pair router, centreline 48.3 mm, skew -0.0 ps on s2 |
| 3-3 | 3 | Don't widen the centre bridge unless the next campaign still fails there | CLOSED: gen/outline.COLD_BRIDGES still has (30.0, 50.0). Plan B found no cut line near capacity |
| 3-4 | 3 (1) | The FPGA's escape ends: a depth band per layer in exit_fans | SUPERSEDED by routes.exit_stacks (EXIT_VIAS default "stack"). **Residual OPEN:** SD_D0 (all three seeds), ETH_MDC (all three, walled at U1001.F20), EMMC_CMD (two), TX_EN (two), EMMC_CLK, SDRAM_A10, TELEM_TX (one each) |
| 3-5 | 3 (2), 7b, 8.1 | The SDRAM ball swap, and the ball list to the gateware | CLOSED: gateware/tools/lpf_compare.py run today: "common balls: 114; mismatches: 0. PASS" |
| 3-6 | 3 (3) | The PHY's RX and the power stages' local nets before fan() | CLOSED in code (POWER_LOCAL_SIG default 1). Residual in row 8-4 |
| 3-7 | 3 (4), 8.4 (4) | The FT2232H's boxed north pins: move the SDRAM and U1202 1.5 mm south, C1214/C1215 by Y1201 | CLOSED: +3V3_FTPHY, +1V8_FTDI and FT_OSCO are whole on all three seeds. C1214/C1215 are under Y1201 (pl_tap19: (53.65, -64.4), (51.95, -67.6), B). The SDRAM was not moved and no longer needs to be |
| 3-8 | 3 (5) | The FPGA rails walled in at their caps | SUPERSEDED by the In4 supply layer. **Residual OPEN:** 7 rails in pieces on every seed (+2V5_CML, +2V5_SMP, +3V3, +3V3_DLY, +3V3_RF, +5V, GND) |
| 3-9 | 3 | Repair is almost useless | SUPERSEDED: gen/negotiate.py (NEGOTIATE default 1); s2 went 71 to 31 |
| 3-10 | 3, 8.6, 14.6, 15.2, 17.1 | The router's own In2 legs don't keep clear of vias (--in2) | **OPEN.** 52 on every seed, all on Q0/Q0_N/Q2/Q2_N (N4). CLK_SM has none now |
| 3-11 | 3 | Only 74-78 of about 165 escape ends get a via | SUPERSEDED by exit_stacks |
| 3-12 | 3 | The rail escapes' ends meet the ring capacitors (C1030, C1070 on B) | Not re-checked at the parts. The FPGA rails are whole on s1 and s2; +2V5_AUXA is in pieces on s3. **OPEN, watch** |
| 3-13 | 3 | An In3 notch over the W face for a fourth layer | SUPERSEDED: on 8 layers In5 is the fourth signal layer there |
| 3-14 | 3, 14.6, 15.2 | Same-net hole-to-hole (HEAT3_I, +3V3, +3V3_RF) | CLOSED: gen/holes.py and router.py's via-spacing rule. s2, s1 and s3 have no hole item |
| 3-15 | 3 | Source-terminate at the FPGA end | **OPEN, optional.** Never tried. No failing net points at it today |
| 3-16 | 3 | Move FB1101 next to the PHY | CLOSED as not needed: FB1101 is 7 mm from U1101 and +3V3_ETH is whole on all three seeds |
| 3-17 | 3, 9.1 | The test-pad row at y 10.4 pulls 18 rails across the board | CLOSED: place_digital.tp_near (TP_NEAR default 1) |
| 3-18 | 3 | Room for the SDRAM's corner pins, and for U1307 and the bead outputs at y -5 to 2 | Not re-checked. s2's log leaves U1307's local net VA_NR "in pieces before the fan-out" (joined later). **OPEN, watch** |
| 3-19 | 3, 9.2, 15.2 (3) | The crossing nets: route them as a group; a planned corridor across the cold slot | **OPEN.** CROSS_FIRST was worse (§8.5). The corridor (the long-nets helper's part C) was never built: nothing in gen/routes.py lays one. PMCU_NRST, PMCU_SCL, PMCU_SDA and PPS_GPSDO fail on every seed by search budget |
| 3-20 | 3 | Open the In2 +3V3 pour in front of the bridges | SUPERSEDED: no supply pour on In2 on 8 layers |
| 3-21 | 3, 4 | Move more control onto I2C | CLOSED: rp10 (MON_SEL on U107 P16, ALERT_N removed, ADC_FTUNE to the pMCU) |
| 3-22 | 3 | The RF block's 54: U501's inputs, G1_*, the ADC lines, the rails | **Residual OPEN:** Net-(U501C--) (two seeds), Net-(U501D--) (one), G1_INJN, G1_TPR and the rails of row 3-8 |
| 3-23 | 3, 8.1 | The planned D301-A1 track 0.135 mm from a telemetry pad | CLOSED: R1437 moved; la10_p13's placement gate is at 0 |
| 3-24 | 3 | "No detours of 50 mm or more" | **OPEN, small.** tools/detour_check.py exists but no gate script runs it. REF_MON is 121.8 mm for about 100 mm, U104 OUT1 99 mm, G1_MUX 91 mm |
| 3-25 | 3, 7b | Classify tools/route_* and this file in the parity manifest | CLOSED: parity_check lists no unclassified file |
| 3-26 | 3 | "Not yet run end to end": the SDRAM fan-side fix, inner-first exit fans, the In2 keep-outs | CLOSED: all ran in every campaign since |

## 4. §4 The delay word, §5 Thermal

| id | § | item | status today |
|---|---|---|---|
| 4-1 | 4 | The gateware takes the delay word's move to U107 | CLOSED: gateware/soc.py and pinmap.py carry it (U107 at 0x20, written by firmware delay.c); lpf_compare PASS |
| 5-1 | 5 | The thermal acceptance (1.43 / 1.91 C, 84.8 C) | SUPERSEDED by the cover model and the timing gates of THERMAL.md §8. On 8 layers: la10_p13 P2f 2.38, P3 4.57, P4 1.23 ps; s2 with its own bridge copper 2.02 / 3.74 / 1.21 (limits 4.6 / 7.0 / 1.5) |
| 5-2 | 5, 17.h | "If anything in the zone moves", re-evaluate | CLOSED for pl_tap19 (same figures as pl_tap18). Standing rule for every later placement |
| 5-3 | 5, 16.2, 17.h | Heater strings and pass devices on 8 layers | CLOSED by the coordinator: BSP295, 1.5 ohm strings, Tj 104.1 / 120.0 C (limit 125). See O5 |
| 5-4 | 17.h (THERMAL.md §11) | "Both sets [of loop gains] need deriving again once the 8-layer layout has its own file" | **OPEN.** build/thermal_layout_ecp5_cover.json is still the 6-layer pl_tap4 layout |
| 5-5 | 5, 15.2, 17.4 | The cover in mech/ | CLOSED for the TRIG OUT opening (J1401, 3.40 mm). **OPEN:** the renders at 8 layers (+0.05 mm) |
| 5-6 | 17.h | The two heater resistors' derating curves (docs/TO_FETCH.md) | **OPEN, a person.** 70 C and 155 C are assumed. Not blocking |

## 5. §6 Open items in order, and both §7s

| id | § | item | status today |
|---|---|---|---|
| 6-1 | 6.1 | Pin swaps within a bank reach the gateware | CLOSED (row 3-5) |
| 6-2 | 6.3 | tune.py: the DCU0 TX/RX pairs, the clock pairs, CLK_SM | CLOSED on s2 for those rows (TX0 +0.9, TX1 -0.0, RX0 +0.0, RX1 -1.4, CLK_SM -0.0 ps). The gate as a whole is OPEN (row 8-13) |
| 6-3 | 6.4 | "Check In1 is solid under every RF line (F.Cu CPWG over In1)" | **OPEN.** No tool checks it. launch_check has --in2 (In2 lines only), --return-vias, --gnss-keepout and the gerber launch-void mode. The 8-layer antipads now hole In1 beside F-to-In2 vias, so this matters more than it did |
| 6-4 | 6.5 | The as-laid row check and refit (X3 / P14); the table to the coordinator | **OPEN** (row 1-3). build/as_laid_fit.json holds the pod's rows A/B only (§11.4) |
| 6-5 | 6.6 | mfg/make_release.py and its three check files | **OPEN** |
| 6-6 | 6.6, 13.3, 17.4 | mfg/cost_estimate.py | **OPEN.** board_info.PCB_LAYERS is 8, but PCB_MODEL is the 6-layer model with no 8-layer factor or template fee, and §13.3 recorded the script timing out at 300 s on its parts lookups |
| 6-7 | 6.6 | The order notes: POFV under the BGA and eMMC; consigned parts | **OPEN** (release) |
| 6-8 | 6.7 | docs/LAYOUT.md's Routing and as-laid sections; README status; routed-copper images; parity_status.json | **OPEN.** LAYOUT.md still has `<!-- ROUTING -->` and `<!-- ROWS -->` at lines 221 and 223. parity_status.json's P25 and P26 notes say "todo" with text from before either was done |
| 6-9 | 6.8, 7b | The ten MMCX test jacks: on the BOM, marked as a production DNP group | **OPEN.** Decided on 2026-11-25, not done: gen/parts.py only has the comment, and mfg/make_release.py knows a `dnp` property but no production group |
| 6-10 | 6.8 | sim/power_paths.py not ported | SUPERSEDED by sim/pi/dc.py as the gate. The file is in sim/ now |
| 7-1 | 7 | "Don't undo": the heater layout, U1403's spot, the clock pins' fixes, the trimmed under-BGA 0402 | Spot-checked only: U1403 is at (49.8, 100.5) on B in pl_tap19. The pass devices and gate resistors were changed on purpose (§17.h). The rest not re-checked |
| 7-2 | 7b | Widening the centre bridge, and any schematic, outline or stack change, need approval | Standing rule. The stack change was approved (P31) |

## 6. §8 The routing agent

| id | § | item | status today |
|---|---|---|---|
| 8-1 | 8.4 (1) | gen/bga.py: no end-of-stack via may block a lane | SUPERSEDED by exit_stacks (row 3-4) |
| 8-2 | 8.4 (2) | The clock section's telemetry out from under U102 | CLOSED: U1407 (29.0, 63.5), U1405 (47.0, 63.75), U1406 (33.25, 64.0), U1414 (24.75, 62.5), all on B, clear of x 36-48, y 70-92 |
| 8-3 | 8.4 (3), 9.2c | U105's shadow: R517, R423, R515, R542 off U105/U107's area | **OPEN, partly done.** R515 moved to (69.79, 125.23) B. R517 (44.26, 125.0), R423 (40.09, 119.5) and R542 (34.15, 123.35) are still on F over or beside U105 (40.0, 123.5, B). DLY_D5 is pin-walled at U105.30 on every seed, DLY_D4 on s3, DET_A from R423.1 on two |
| 8-4 | 8.4 (4), 10.4, 10.10 | The boxed single pins | VIN_F, LM_CAP, Q1_G, OV_TOP, VIN_EN, VIN_OV: CLOSED ("PIN PATH U1301.2 to R1303.1: laid"; none in pieces). HMUX_SS, MUX_ILM, VCCA_PG, USB_DM_F, G1_CK, G1_INJP, FF_EN_A, INJ1_N: CLOSED (whole on all three). **OPEN:** HMUX_OV2 and G1_INJN (every seed), +5V_HEAT_BUCK and ISNS_5V_BUCK (two seeds), PMCU_SCL at U407.45 (row 3-19) |
| 8-5 | 8.4 (5) | A campaign to 0, then DRC 0, --in2, tune, as-laid, release | **OPEN** |
| 8-10 | 8.5, 10.5, 15.4 | "Make these the defaults in gen/routes.py once a campaign confirms them" | **OPEN (N6).** Still set by build/la10/campaign.sh. routes.py's own defaults: IN2 cost 3.0 (kept 1.6), PAD_VIAS_ALL 0 (1), EXIT_LAYERS all four (F), SMALL_VIAS empty (sig,bb), POWER_CLASS 0 (1), PAIR_ROUTER empty (pairs), GND_FINAL 0 (1) |
| 8-11 | 8.6b | board_info.BOARD_H = 155.5 for launch_check's gerber mode | CLOSED as written (the gerber origin is the board's far edge, y = outline.L). To re-check with the page and origin change, and in gerber mode at release |
| 8-12 | 8.6c, 10.6 | Pairs: both legs on one layer class, equal via counts, matched in delay | **OPEN.** s2: 28 of 35 rows pass. 16 of 26 pairs were laid coupled. Failing: injection lane 0 (-32.2 ps) and six rows with a leg in pieces (DLY_OUT, REFCLK via OUT0_N, REFCLK1 via OUT3_N, sampler 0's output via G0_MQB, injection lane 1 via G1_INJN) |
| 8-13 | 8.6c | A skew gate run with the release gates | CLOSED as a tool (sim/pair_skew.py, in build/la10/cgates.sh). In git-ignored build/, see row 15-22 |
| 8-14 | 8.6d, 10.9 | ISNS_* in the power class, 0.6 mm or more; the 5 V entry as a pour with 3 or more vias per layer change; no via above 1.0 A | **OPEN.** ISNS_5V and ISNS_HEAT are in pieces on every seed, ISNS_5V_BUCK and ISNS_3V3 on two. s2's dc.py flags one 0.25 mm via carrying 2.91 A of +5V at (56.35, 70.05): §10.9's "single via beside U1304", still there |
| 8-15 | 8.6d, 17.1, 17.4 | Precision rails under 1 % copper drop | **OPEN.** s2: +3V3_PLL 0.592, +3V3_RF 0.788, +2V5_CML 0.861, +1V2 0.331 pass. +1V2_VCCA 1.362, +2V5 1.121, +3V3_DLY 1.048 fail. Planned (la10_p13): +2V5_SMP 1.059 fails |
| 8-16 | 8.6d | "If the pod's remote sense is adopted, the coordinator brings it here" | CLOSED as not needed, conditionally. All seven TPS7A9401s here sense at their own output (netlist: U406 SNS on ISNS_CML, and so on). The pod needed remote sense because +2V5_CML reached the ADCLK944 at 2.360 V. Here the rail's copper drop is 0.861 % on s2, about 2.47 V at the load against a 2.375 V minimum. It reopens if +2V5_CML goes over 1 % |
| 8-17 | 8.6e | Widen +1V2's island neck | CLOSED: +1V2 0.331 % on s2 |
| 8-18 | 8.6e, 9.2c, 10.7 | P26: 100 pF and 100 nF within 1 mm of each supply pin; 1 uF per flip-flop | CLOSED: 15 of 15 pins (§10.7); gen/p26.py has C1472-C1476, a 1 uF at U201, U301, U710, U810 and U1403 |
| 8-19 | 8.7 | tune.py on the routed pairs, the as-laid rows, the release | **OPEN** (rows 8-12, 6-4, 6-5) |

## 7. §9 The layout rework agent

| id | § | item | status today |
|---|---|---|---|
| 9-1 | 9.1, 9.2c | Knobs "behind environment knobs until trials settle them"; "remove them if they stay unused" | **OPEN, clean-up.** ESC_DEST, ESC_SOUTH, exit_vias need/all, exit_lanes (EXIT_V3), DIG_IN3, CROSS_FIRST, IN3_SDRAM, LONG_FIRST and L8_COSTS all lost their A/Bs and are still in gen/bga.py and gen/routes.py (27 references) |
| 9-2 | 9.2, 9.2b | The W face's southbound nets: ESC_SOUTH, then the pin re-plan by direction | CLOSED: the 11 zone-bound lines are on bank 3 (§10.1); lpf_compare PASS |
| 9-3 | 9.2c | Return vias for four planned clock vias | CLOSED: la10_p13 --return-vias passes on the planned copper |
| 9-4 | 9.2c | CLK_SM's In2 corridor not planned | SUPERSEDED by the coupled pair router (row 3-2) |
| 9-5 | 9.4 | The gate's GNSS-class clearance and MMCX antipad false alarms | CLOSED: la10_p13 at 0 |

## 8. §10 Layout agent 3 and its helpers

| id | § | item | status today |
|---|---|---|---|
| 10-1 | 10.1 | The gateware's pinmap.py, pins_provisional.json and dc_platform.py after the re-plan | CLOSED (lpf_compare PASS) |
| 10-2 | 10.4 | Postage stamps on a failed net | CLOSED: gen/stamps.py, tools/route_stamps.py |
| 10-3 | 10.4 | Don't use Freerouting | Stands. It was run once, as the owner's option D, as a test only (§15) |
| 10-4 | 10.4 | The long zone-bound runs: the pMCU or a buffer nearer the centre bridge | **OWNER (O4)** if the corridor fails |
| 10-5 | 10.6 | The pair router's hug | SUPERSEDED by gen/pairs.py (the pod's coupled router). Its default is still off (row 8-10) |
| 10-6 | 10.6, 10.7 | The sampler-to-mux lines' asymmetry (G?_MQ against G?_MQB, +28.6 ps) | Lane 1 CLOSED: -0.0 ps on s2. **Lane 0 OPEN:** G0_MQB is walled at U711.15 on every seed, "left in pieces before the fan-out" by the local-net stage |
| 10-7 | 10.6, 10.7 | CLK_FO2 +16 ps | CLOSED: +2.4 ps on s2 (limit 4.0) |
| 10-8 | 10.6b | Two router fixes ported from the pod, "untested in a build" | CLOSED: in every build since |
| 10-9 | 10.7 | Still walled on planned copper: G1_INJP/N, G0_INJP/N, CLK_S1_P, LOOP0_P, LOOP1_P, G0_MUX_N, Q2_N at C304.1 | All CLOSED but two. **OPEN:** G1_INJN (R814.1, every seed); G0_INJP/N route coupled but miss skew (row 8-12) |
| 10-10 | 10.7 | routes.fan draws a dangling stub at each P26 pin | CLOSED: tidy's covered-stub removal; s2's two dangling items are elsewhere (row 1-2) |
| 10-11 | 10.8 | The taps not yet on their lines: R?05/R?06, R?84/R?85, R1441/R1442, R1429, R1440, R719/R819 | CLOSED for placement: la10_p13's branch rule counts 25 taps, 0 over 1.0 mm. **OPEN:** G1_TPR, R819's far side to its MMCX, is walled at R819.2 on every seed |
| 10-12 | 10.8 | No fence via within 1.5 mm of U?04's pins 16-18 | Not re-checked. ATTA_LE and ATTB_LE are whole on all three seeds |
| 10-13 | 10.9 | +5V / ISNS_5V under U1304: 0.4 mm on B for 7.2 mm at 2.91 A, and a single via | **OPEN** (row 8-14) |
| 10-14 | 10.9 | VCCA "likely over 1 %": the 0.2 mm In2 rail escape inside the ball field | **OPEN.** Confirmed: +1V2_VCCA 1.362 % at VCCHTX on s2, 1.02-1.36 % across the seeds |
| 10-15 | 10.9t | P28 option Y: the schematic done, the placement not | CLOSED: U712/U812 placed and gated (§10.9s); on s2 the tap legs are +0.0 / +0.2 ps and both loop lines pass |
| 10-16 | 10.9s | Lane 0's loop line on one layer class | CLOSED: -0.0 ps, range -1.2 to +0.9, on s2 |
| 10-17 | 10.9s | RX_SEL walled at U811.9 | CLOSED: whole on all three seeds |
| 10-18 | 10.9s | The pod's serdes_eye.RX picks pair_skew rows by index | Not mine: a shared file whose owner is the simulation side. For the coordinator or S5 |
| 10-19 | 10.9t | The mux move (ii) | Held by the coordinator; nothing to do here |
| 10-20 | 10.10 (4) | The evidence for 8 layers | CLOSED: decided (P31) |

## 9. §11 to §13 Layout agents 4, 5, 6

| id | § | item | status today |
|---|---|---|---|
| 11-1 | 11.1, 13.4 | JLCPCB's 8-layer stack table, and "settle the stack and re-solve the RF widths if F/In1 changes" | Table CLOSED (STACK_8LAYER_PLAN.md §1.1, the same 0.2104 mm under F). **The cart and dialog check: OWNER (O1)** |
| 11-2 | 11.2 | FAST_F, IN2_OUTER, PIN_VIAS_AUTO, PIN_LEGS "untested in a build" | CLOSED: built since. PIN_LEGS was replaced by PIN_PATHS (§13.1) |
| 11-3 | 11.4 | `--sync-values` refuses the installed board | **OPEN** with O3: the installed board is still that one |
| 12-1 | 12.4 (1) | Widen the fast nets' via ban instead of shrinking holes | CLOSED: s2 log line 8, "22 fast nets' vias kept 1.31 mm from the other nets' In2 lines" |
| 12-2 | 12.4 (1), 13.1 | Report the shrunk-hole count per build, target 0 below the floor | **OPEN (N5).** s2: 14 below the target, 10 below the floor |
| 12-3 | 12.4 (3) | Holes on every plane a fast via passes without joining | CLOSED: antipads.rule8 |
| 13-1 | 13.1 | The fast-net via ban, the ground-via rules (a) to (c): "untested in a build" | CLOSED as code. Their targets are not met (rows 12-2, 13-5) |
| 13-2 | 13.1 | SM_GND needs Q2_GND's move | CLOSED: moved in revb_plan (§14.1); CLK_SM has no --in2 or return-via item on s2 |
| 13-3 | 13.1 | The Power_VIN class fix "untested" | CLOSED: VIN_F, VIN_EN, VIN_OV, OV_TOP whole on all three seeds |
| 13-4 | 13.4 (5), 14.1 | P29 in the router | CLOSED as code. The gate has 1 item (row 13-6) |
| 13-5 | 13.4 (3) | GND VIA UNJOINED 0 | **OPEN.** s2's log: 28 of 144 fast vias; launch_check --return-vias: 22 with none within 1.0 mm, 6 unjoined, on G0_MUX, G1_MUX, U104 OUT0/OUT1, P2C_CLK, REF_MON, RX2, TX1, LOOP0_N, SQ2_N, OSCinP, Q0/Q0_N |
| 13-6 | 13.4 (3), 14.7, 17.1 | --gnss-keepout 0 | **OPEN.** One item on every seed: G0_D's via "at (34.60, 131.70) inside GNSS can SH702". That is placement (34.6, 51.7), the inner end of lane 0's P30 tunnel. _p30_tunnel should exempt it and did on 6 layers (p30d: 0). To find what changed on the routed 8-layer board |
| 13-7 | 13.4 (6) | The 18 FPGA-ball nets need an exit on In3 or In4 | SUPERSEDED (row 3-4) |

## 10. §14 Layout agent 7

| id | § | item | status today |
|---|---|---|---|
| 14-1 | 14.1 | negotiate.py "not yet run on a board" | CLOSED: the default, in every campaign since |
| 14-2 | 14.4 | The 15 twisted pairs: rp8's swaps, and the gateware's inversions | CLOSED: gateware/dc_platform.py SERDES_INVERT (tx0, tx1, rx2); soc.py applies them |
| 14-3 | 14.5, 14.6 | la7_c1 s1/s2 hung in the sweep | CLOSED: gen/sweep_fast.py and sweep_trim_r; the 560-board check (§15.2) |
| 14-4 | 14.6 | The duplicate short joins at the mux legs; branch_rule could skip copper over its own net's line | **OPEN, optional.** Cosmetic; the rule reports 0 over |
| 14-5 | 14.6 | Watch V25_FBPG at R1333.2 | CLOSED: whole on all three seeds |
| 14-6 | 14.7 | U411 moved 0.60 mm: P26 and Kelvin checks pending | CLOSED (the clock-column helper: no P26 pin, Kelvin legs unchanged) |
| 14-7 | 14.7, 15.2, 15.5 | U411's ground paddle keeps 2 vias, not 4: "to check at release" | **OPEN, small.** My reading: the INA3221 draws well under 1 mA and its pad is a ground tie, not a heat path, so 2 vias suffice. Not yet checked against the data sheet's layout note |
| 14-8 | 14.7 | IN1_N, USB_DM_F, VCCA_PG fixes reverted | CLOSED another way: all three are whole on every la10_k2 seed |
| 14-9 | 14.7 | la7_c2 s2's 7 new DRC violations | CLOSED: holes.py, the via-spacing rule, tidy's covered stubs. None of those kinds on la10_k2 |
| 14-10 | 14.5 | Plan B, growing the board | Not taken (the gain was 6-11 nets). The strategy review may revisit the size |

## 11. §15 Layout agent 8

| id | § | item | status today |
|---|---|---|---|
| 15-1 | 15.2 | Lane 0 needs its own VT plan | CLOSED: p30h (R712 on B, G0_VT 0 mm inner) |
| 15-2 | 15.2, 15.4 | P30 rerun on the final routed copper | **OPEN.** For S5, on the release candidate |
| 15-3 | 15.2 | A late step must never lose the work before it | CLOSED: neg.kicad_pcb is saved at once (it is beside s2's board); the repair is guarded |
| 15-4 | 15.2 | hole_clearance from tune.py, neck_clear and tidy | CLOSED (row 3-14) |
| 15-5 | 15.2 | --in2's partner-via exemption | CLOSED on 6 layers and pushed. On 8 layers see N4 |
| 15-6 | 15.2 | CLK_SM's one foreign via (Net-(C507-Pad1)); Q0 not coupled | CLOSED: CLK_SM has no item on s2; Q0 and Q2 are both laid coupled (log lines 351, 360) |
| 15-7 | 15.2 | The planned-copper dangling stubs at U508.5, U513, U1407.7 | CLOSED: tidy's covered-stub removal |
| 15-8 | 15.2, 15.5 | copper_edge_clearance at the slot (69.0, 24.0) | CLOSED: no edge item on any la10_k2 seed |
| 15-10 | 15.2 (1) | The clock column's +3V3_PLL / RF / DLY hops planned | CLOSED: gen/hop_plan8.json, "0 hop plan refused". On the routed board +3V3_DLY is 1.048 % (row 8-15) |
| 15-11 | 15.2 (1b) | DLY_IN/OUT, U104 IN1, DCLK_DECL | DLY_IN and IN1 CLOSED (gen/clu8.py). **OPEN:** DLY_OUT_P/N (every seed, walled at U105.20/21 and R152/R153), DCLK_DECL (two seeds) |
| 15-12 | 15.2 (2) | U104's output pairs | OUT1 CLOSED (coupled, 99 mm). **OPEN:** Net-(U104-OUT0_N) walled at U104.10 and Net-(U104-OUT3_N) at U104.16, every seed |
| 15-13 | 15.2 (6) | The pin-walled four: USB_DM_F, VBUS_S, HMUX_OV2, G1_INJN | USB_DM_F CLOSED. **OPEN:** VBUS_S (walled at C1322.1), HMUX_OV2, G1_INJN, every seed; and VBUS at J1201.A9/B4 |
| 15-14 | 15.2 (4) | Cut the long nets at the netlist: C2, A1, M1, N3, G2, F1, T1, the TRIG block | CLOSED: rp10/rp11, pl_tap13+. PMCU_NRST was kept as a direct line "in the corridor", which does not exist (row 3-19) |
| 15-15 | 15.2 | The MON_SEL polarity bug | CLOSED: gateware/soc.py line 263, with its test |
| 15-16 | 15.2 | The fw/gw sub-helper's test changes need evidence | CLOSED: CLAUDE_CODE_CHAT.md lines 5192-5204 (the +12 mA bound reverted to +5 mA, a simulator artifact; each whole-cycle test fails on its planted fault) |
| 15-17 | 15.2 | CC1/CC2 ESD | CLOSED: U1205 TPD2E2U06 in the netlist; moved 1.2 mm west in pl_tap19 (approved) |
| 15-18 | 15.2 | Bridge fills (part B): no-fill areas, the crossing-layer rule, thermal.py from the board's copper | CLOSED here: routes.BRIDGE_FB and BRIDGE_SIG_RULE default on; cgates.sh measures each board's bridges. The pod's copy of the function is the coordinator's |
| 15-19 | 15.2 | The sensors.c push denied | **OWNER (O2)** |
| 15-20 | 15.3 | Release: the final placement in a tracked file, with one make script through the whole lineage | **OPEN.** The lineage pl_tap6b to pl_tap20 and its make scripts are in build/ |
| 15-21 | 15.3 | Release: the frozen netlist and library into hardware/ | **OPEN.** hardware/checks/netlist.net equals rp12's today; the frozen library is only in build/frozen_hw_rp12/lib |
| 15-22 | 15.3 | Release: the gate script into tools/, frozen-tree diffs folded into gen/ | **OPEN.** No tools/gates.sh. gen/ is all tracked (57 files, hop_plan.json and hop_plan8.json among them) |
| 15-23 | 15.3 | Release: the exact recipe in docs/LAYOUT.md | **OPEN** |
| 15-24 | 15.3 | Release: a clean rebuild from a fresh clone, compared with the frozen board | **OPEN** |
| 15-25 | 15.2 | Neither repo's parity_status.json has P30 | CLOSED: P30 and P31 are there ("wip") |

## 12. §16 Layout agent 9

| id | § | item | status today |
|---|---|---|---|
| 16-1 | 16.2 | The bridge option: In2 widened to 0.28 mm over the slot, In3 cut | CLOSED in code (bridge_width_step). s2's log: 0 In2 50 ohm segments cross a bridge today |
| 16-2 | 16.3 | The 6-layer inner pairs are 78-87 ohm | SUPERSEDED: on 8 layers the legs are 0.12 / 0.15 (100.1 ohm) |
| 16-3 | 16.3 | "Pair to pour" table in this repo's SIMULATION_PLAN.md, not pushed | **OWNER (O2)** |
| 16-4 | 16.c | Left by the clusters helper: G1_INJN, USB_CC2, R520-Pad2, REF_MON, OUT3_N, DLY_OUT, OUT1_N, DLY_IN | USB_CC2, R520-Pad2, OUT1_N, DLY_IN, REF_MON: whole on all three seeds. **CLOSED 2026-12-18 (the pod's E6):** on rp18's frozen placement all eight are whole on a full route (seed 4, 109 nets in pieces, none of these); REF_MON, OUT3 and DLY_OUT are planned lanes (gen/lanes.json v11), whole before the router runs |
| 16-5 | 16.5 | 8-layer follow-ups: pair widths, In4 pours for the precision rails, the antipad plan, the bridge width step | CLOSED in §17's code |

## 13. §17 Layout agent 10 and its helpers

| id | § | item | status today |
|---|---|---|---|
| 17-1 | 17.2 | "A 6-layer build A/B is still to run" | CLOSED by §17's own later line (la10_p6 equals la9c_g18). Not re-run today |
| 17-2 | 17.2 | tools/launch_check.py "not yet pushed to the pod" | CLOSED: parity_check shows no difference in it |
| 17-3 | 17.2 | The gates use Layout agent 9's tree8 copy of dc.py | CLOSED: build/la10/gates.sh and cgates.sh default to the live sim/pi |
| 17-4 | 17.4 (1) | s2's board to the simulation agent for P29 | **OPEN.** For S5 when it asks |
| 17-5 | 17.4 (2) | The In2 0.12/0.15 pair across a slot bridge; then decide BRIDGE_FAST_F | **OPEN.** S5 solves it. BRIDGE_FAST_F stays off meanwhile |
| 17-6 | 17.4 (3), 17.c, 17.c2 | G1_INJN: an F escape from R814.1 to a via at (41.35, 57.94) | **OPEN.** A draft, hand-checked on la10_p11 only. Any change near G1_VT goes to the P30 rerun |
| 17-7 | 17.4 (4), 17.c2 | REF_MON's bias column (build/pl_tap20.json) and build/la10/clu2/clu8_cand.py | **OPEN.** Neither was built or checked. REF_MON is whole on la10_k2 without them, at 121.8 mm with 3 return-via failures |
| 17-8 | 17.4 (4), 17.c2 | OUT3_N's escape to (49.30, 63.50): its ground via; DLY_OUT: R152/R153 about 0.8 mm west | **CLOSED 2026-12-18 (the pod's E6):** the la9/la10 escapes no longer apply; on the frozen placement OUT3 and DLY_OUT are planned lanes, whole before and after the route |
| 17-9 | 17.4 (5a) | +2V5_SMP's trunk R1404.1 to U1403 lays 7.7 mm on In2/In5 | **OPEN** (1.059 % on la10_p13) |
| 17-10 | 17.4 (6) | The stack-up written into the .kicad_pcb | **OPEN.** s2's board has no `(stackup` block |
| 17-11 | 17.4 (6) | cost_estimate at 8 layers | **OPEN** (row 6-6) |
| 17-12 | 17.4 (6) | Gerbers In1-In6; launch_check's gerber mode on them | **OPEN** |
| 17-13 | 17.4 (6) | The final-copper EM and PI (P29, P30, bank job 3, the circuits) | **OPEN.** S5 |
| 17-14 | 17.4 (6) | parity_check at release | **OWNER (O2)** today |
| 17-15 | 17.h | Layout names still saying Q50?-C or Q50?-B | CLOSED: gen/project.py:91 lists both -C and -D; gen/placement.py's _put_two maps -B to -G and -C to -D (lines 2040-2042), so line 2158's old name resolves |
| 17-16 | 17.h | The real drain-pour outline into the Tj gate | CLOSED: THERMAL_POUR_GROUPS from build/la10/tools/pour_frames.py |
| 17-17 | 17.c | U104-IN1_P's planned via taken by +2V5_SMP | CLOSED: _prec_reserve; IN1_P is whole on all three seeds |
| 17-18 | 17.c | REFBUF_SEL (U104.2) walled | **OPEN:** in pieces on s2 and s3 |
| 17-19 | 17.c2 | la10_d0 and la10_dfa stopped before writing a board | Nothing to recover. Their questions are rows 17-6 to 17-8 |

## 14. From this agent's brief, not in the hand-off

| id | item | status today |
|---|---|---|
| B-1 | The PCB on a correctly sized sheet, board just inside the margins; page and origin as one constant in gen/ | **OPEN (N2).** board_info.ORIGIN = (25.0, 105.0) is already the one origin constant, and gen/board.py, gen/silk.py, tools/pcb_check.py, route_view.py, label_check.py, readme_figures.py and launch_check.py read it. The page is not a constant, and setting it fails. Scratch scripts under build/la*/ hard-code (25, 105) |
| B-2 | tools/translate_board.py from the pod | Not there yet (no such file in ~/pcbs/DroneChirp-TXR/tools/ today) |
| B-3 | The strategy review's reports | Not there yet (no ~/pcbs/DroneChirp-TXR/docs/review/) |
