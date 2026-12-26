# DroneChirp-ECP5 layout: the floorplan and why

> **Work in progress (2026-12-01, 20:15).** The board is now 8 layers (JLC08161H-7628; docs/STACK_8LAYER_PLAN.md), and
> the floorplan below is unchanged. The placement is frozen in **hardware/placement.json**, which
> tools/make_placement.py remakes from hardware/placement_base.json and nine tracked steps: the heater re-rank, the
> slow ADC group, netlists rp14-rp16's parts, decoupling at the pins, SMA REF IN / PPS IN 14 mm apart (x 33 and 47),
> and room for planned copper. Netlist: build/frozen_hw_rp18. The copper is built in this order (docs/HANDOFF_ROUTING.md
> §18.0, §19): 20 planned lanes for the fast pairs and long slow nets (gen/lanes.json), In4 as a planned split plane with
> every rail and GND joined by plan (gen/railplan.py), then the router for local nets only, then rip-and-rework steps
> (gen/rework.py, tools/route_rework_recipe.json). Since 2026-12-25 hardware/ holds the
> board routed to the end (docs/HANDOFF_ROUTING.md 19.e), with two shallow notches in the top edge at the XT30 and the RJ45 (gen/outline.py PLUG_RECESS). Several tables below (the stack-up, the fiducials) still describe the 6-layer
> board; this note supersedes them until they are rewritten.

The board is one rectangle, 80 x 236 mm, with six layers. The pod's RF body (DroneChirp-TXR rev B: the 5 GHz clock, the
retiming flip-flops, four filter rows a channel, the GNSS strip, the heater-held zone) is reused as a block. The
digital region (the ECP5, its memory, Ethernet, USB, storage and the drone's power) stands above it, away from the zone.

![placement](images/ecp5/placement.png)

## The board

| Feature | Where | Why |
|---|---|---|
| Frame | The pod's: x 0-80 across, y down. The pod's body keeps y 13 to L = 155.5; the digital region is y -80 to 13 (gen/outline.DIG_Y0) | The pod's placement, plans, thermal model and rows run unchanged in their own coordinates |
| Outline | 80 x 236 mm rectangle (outline.OUTLINE; the pod's T and its tongue are gone) | Width set by each channel's four filter rows, as on the pod |
| M3 holes, plated, ground | (4, -76), (76, -76), (24, 150.5), (56, 150.5), and (3.5, 6.5), (76.5, 6.5) at the long edges between the digital region and the cold end | The four corners hold the board; the middle pair keeps the 236 mm board from flexing at the cold slot. None is in the zone: a standoff there would be a heat path |
| Top-edge connectors | XT30 J1301 (21.5, -65.4), USB-C J1201 (44, -76.3; its PCB-edge line on the edge), RJ45 J1101 (63.8, -67.8): mouths up | The drone's power, the bench and the network on one edge, away from the RF jacks |
| Far-edge jacks | SMAs J201 OUT A, J101 REF IN, J402 PPS IN, J301 OUT B at y 148.5; TRIG OUT MMCX J1401 (75.5, 151.5) | As the pod: cables leave along the board's axis |
| Long-edge connectors | GNSS SMAs J701 (left, y 32) and J801 (right, y 47.5), JST-GH: F9P A J901 / F9P B J902 (y 17.5, cold end), TELEM J1502 (left, y -6) | The antennas enter at each GNSS lane's outer end; the drone harness's GH-6s at the cold end and the digital region |
| Cold slot | y 24-27, bridges as the pod's (x 0-1.5, 11-18, 30-50, 62-69, 78.5-80) | Cuts the zone off from the digital region and the regulators |
| SMA slot | y 141.3-144.3, bridges at the jacks' lines and the edges | Cuts the zone off from the jacks' cables |
| Fiducials | three: (10, -77.5), (70, -77.5) and (40, 148.5) between the middle jacks | JLCPCB's assembly, spread over the whole length |

### Stack-up and rules (gen/board.py, gen/project.py)

JLCPCB JLC06161H-7628, 1.6 mm:

| Layer | Use |
|---|---|
| F.Cu | parts, the RF lines (50 ohm CPWG over In1: 0.29 mm line, 0.25 mm gaps over the 0.2104 mm prepreg; sim/rf_lines.py), the SerDes pairs, the BGA's outer escapes |
| In1.Cu | solid ground: the reference under every RF line and every SerDes pair |
| In2.Cu | signals and supply pours; the RF crossings as 50 ohm stripline (0.22 mm between In1 and In3's fill) |
| In3.Cu | signals and the FPGA's +1V2 island; kept clear under the In2 RF crossings |
| In4.Cu | solid ground (cut on the slots' bridges, with the inner fills: the thermal model's bridge conductance) |
| B.Cu | parts (the heaters, the BGA's decoupling, the chips under the clock section), fills |

Rules: the smallest track and gap are **0.12 mm since 2026-12-24** (0.15 mm before), and vias may stand in the pads of any chip,
filled and capped. The owner was asked "may tracks and gaps go down to 0.12 mm (now 0.15), with more filled vias inside chip
pads?" and answered "Yes and yes." It is a choice, not an accident of a router: 0.15 mm or more wherever nothing forces less.
The 50 ohm lines, the pairs, USB, the Ethernet pairs and the drone's input keep 0.15 mm by their net classes. Inside the ball
fields (rule area BGA_FANOUT): 0.1 mm, vias 0.3/0.15. Vias elsewhere 0.45/0.25, or 0.35/0.2 where that does not fit. JLCPCB's
limits are 0.09 mm and 0.25/0.15. Net classes by name
pattern: Power_VIN, Power_Heat, Core, HS (SDRAM, RGMII, microSD), USB, MDI, RF and DIFF (gen/project.py).

## The floorplan

| y | Region | Contents |
|---|---|---|
| -80 to -45 | top edge | XT30 and its protection (fuse, TVS, LM74800 with back-to-back FETs, INA226), the main LM76005 5 V buck, the USB-C with the FT2232H under it, the RJ45 with the LM61460 3.3 V buck under it, the status LEDs |
| -45 to 13 | the FPGA's region | SDRAM north of the FPGA (its long axis toward it), the FPGA U1001 at (41, -14.5), the eMMC and the hinged microSD at bank 7's corner (west), the flash and JTAG at bank 8's corner, the PHY by bank 2 (east), the core buck, the VCCA and 2.5 V LDOs and the SerDes beads at the south-east corner, the heaters' own LM76005 low on the right (49 mm from the main one), TELEM's buffers on the left edge |
| 13 to 24 | the cold end | the pod's three TPS7A9401s, the delay chip's and the samplers' LDOs with their INA226, the F9P connectors and their TCA4307s, the LEDs |
| 27 to 141.3 | the zone | the pod's body: GNSS strip, flip-flops, clock section, banks, stubs, detectors, attenuators; the second fan-out, the monitor switch and sampler, the delay chip, the telemetry chips |
| 144.3 to 155.5 | the far end | the jacks, two M3 holes |

**Kept free on purpose:**
- the SerDes corridor south of the FPGA on F.Cu (x 31-51, y -4.7 to 12.5): its TX/RX pairs leave on the top layer,
  over In1, into the pod's body through the cold slot's centre bridge;
- the river between the SDRAM and the FPGA;
- bank 6's west face, whose lines leave on In2/In3.

### The digital region by hand (gen/place_digital.py)

Every chip and connector is anchored. Every part whose spot the rules cannot know is placed by hand (`hand_place`):
- each switching regulator's loop as its data sheet draws it: the LM76005's input capacitors on PVIN/PGND, the IHLP
  inductor 1.9 mm off SW, the output capacitors at its far pad, the feedback divider away from SW;
- the LDOs, the shunts, the LEDs;
- the FPGA's and the eMMC's decoupling on their vias.

The rules hang the rest on their pins.

### The BGA (gen/bga.py)

**Via-in-pad, not dog-bones.** JLCPCB fills and caps vias in pads (POFV) at no extra charge on six layers, and
ECP5-2ADC-2DAC was built that way and worked. A dog-bone at 0.8 mm pitch would take the F.Cu channels the outer rings
need.

**The escape by construction:**
- A ball whose straight path to the package edge crosses no ball leaves straight out on F.Cu.
- Any other ball leaves along a midline between two rows, one track per midline per layer, on the first free layer in
  the order F.Cu, In2, In3, B.Cu.
- The SerDes balls (rows W and Y) leave on F.Cu with no via: the TX pairs of row W through the gaps Lattice left in row
  Y. In1 stays solid under them from ball to receiver.

The plan escapes 163 balls with none failed, using 212 vias. The eMMC's place (153 balls at 0.5 mm; the chip is not fitted) is escaped the same way:
13 signals, 29 vias.

**The decoupling:**
- 100 nF capacitors stand on the bottom spanning a supply ball's via and a ground ball's via, 0.8 mm apart. The loop is
  the two vias and nothing else (TN-02038 3.5).
- They use a trimmed 0402 land (C_0402_1005Metric_BGA, courtyard 1.55 x 0.75 mm). The trimmed land doubled the sites
  that fit.
- Neighbouring courtyards keep 0.08 mm, so the pads keep the ball field's 0.1 mm.
- What does not fit stands in rows round the package.

**No pin swaps.** A swap would remove every crossing but shorten the escapes by only 1-6 %, and the gateware is built on
build/fpga_pins.json.

![BGA escape](images/ecp5/bga_escape.png)

### The SerDes and the clocks into the FPGA

- **DCU0's lanes:** TX0/TX1 to the flip-flops' D inputs and RX0/RX1 from the GNSS samplers. They are coupled 100 ohm
  pairs on F.Cu over In1, matched within each pair (gen/tune.py).
- **The pairs' exits** sit at y -5.0 in the order TX0, RX0, RX1, TX1, REFCLK, REFCLK1 (x 35.6 to 48.4). From there the
  pairs run south through the corridor and the cold slot's centre bridge.
- **The 5 GHz clock and the TX lanes stay in the zone,** south of the cold slot. Nothing digital crosses the bridge
  but the SerDes pairs, the reference clocks and the pMCU's lines.
- **The LMK1D1204's three AC-coupled outputs** (REFCLK, REFCLK1 and P2C_CLK) have their DC blocks side by side at the
  FPGA end.
  - REFCLK's and REFCLK1's pairs stand upright 1.5 mm past their escapes, in their own lanes.
  - P2C_CLK's pair stands west of the package, where its line turns north to bank 6.
  - The rules had first split each pair, by up to 36 mm.

## The RF block: what differs from the pod

The pod's body (gen/placement.py, gen/revb_plan.py, gen/bank.py) is placed by the pod's own code, adapted to this
netlist:
- net aliases (+2V5_CML is +2V5_SMP, REF_SQIN, GNSS_EN);
- pod parts that this board lacks are skipped;
- PLACE_LENIENT lists any hand-plan mismatch.

This board adds:

| Part | Where | Why |
|---|---|---|
| Second fan-out U1401 (ADCLK944) | (40.6, 62.0), between the samplers, its legs planar on F.Cu | Clocks the two GNSS samplers and the monitor sampler (docs/TELEMETRY.md). Its input legs (CLK_FO2) are laid by plan in the 0.95 mm between its pins and U103's, P wrapping round N; every S0 leg is planned too (the router found G0_CKB walled in) |
| Monitor switch U1402 (PE42540, absorptive) | (40.5, 131), midway between the two post-filter taps | Picks channel A or B for the monitor; each line always carries the same 520 ohm shunt (0.41 dB), so selecting never changes the outputs |
| Monitor sampler U1403 (NB7V52M) | bottom, (49.8, 100.5), mid-zone in the centre column, its parts round it on B.Cu | The fifth 1-bit sampler into DCU1's RX. Under the clock section (48.6, 62.5) its 0.265 W put the fan-outs at 85.3-86 C, over their 85 C rating; here the switch-to-sampler line is 35 mm (was 72), CLK_SM 45 mm on In2, RX2 111 mm to the FPGA. It stays powered: toggling it would move channel B's rows by up to 1.1 C ("Thermal") |
| Delay chip U105 (MC100EP196B) | bottom, (40, 123.5), in the zone | In the SerDes reference path: it sets where the data sits in the flip-flops' eye. Its delay moves 1.5-3.3 ps/C; the cold end swings 30 C lab to flight (45-100 ps, over 25 % of the 200 ps UI), so it stays in the zone (about 5 ps) |
| GNSS SMAs J701/J801 | on the long edges at each lane's outer end | No U.FL on a field input (Prompt 45). The lanes enter their input cans at the outer end: jack to SAW0 17.3 / 23.4 mm, about 0.2 / 0.3 dB |
| MMCX test points | ten (BWMMCX-KE), each through a 1 k pick-off on a live line (0.21 dB while probed; 470 ohm on the spare outputs) | The coordinator's rule: the largest pick-off the instrument still reads |
| Telemetry | the ADS7128, the Vtune follower, the two ADL5904s and a TMP1075 under the clock section; seven TMP1075s round the zone; BME688, LSM6DSO in the digital region | docs/TELEMETRY.md |
| Output sections (attenuator to jack, both channels; 2026-11-26, S2c's output match) | on each line x 14 / 66, y 130-148.5: C?16 under the attenuator (its body on the side away from the attenuator's LE/CLK/DATA pins), R?09, C?17, R?10, R?11, then R?12 (outward) and D?01 (inward) across the line at y 139.78; the jack feed from there to J?01.1, 7.7 mm at 0.15 mm (gen/placement.out_tight, gen/routes.out_arms) | docs/SIMULATION_PLAN.md 5: S22 at the jack -20 dB nominal, -17 dB on the worst board. Each shunt's line-side pad edge is 0.28 mm from the line's centre on its own arm (the router had tied R?12 through D?01's pad, 1.75 mm); the unfitted amplifier's DC blocks keep their footprints with a pad on the line; the pad is 95.3 / 71.5 / 95.3 ohm. On the pod the set takes the worst board from -11.2 to -18.4 dB |
| Post-filter taps (both channels; 2026-11-26, the coordinator's tap rule) | each on the line between the stubs and the attenuator, its POSTF pad centred on the line, one a row: the OUT TP's 1 k (R1443/R1444, outward), the detector's 220 ohm (R?07), the monitor's 470 ohm (R1411/R1412; both inward); gen/routes.on_line_pads lays the line pad to pad through them | The pod's 3D tap model: two taps on a shared 0.4 mm branch put 0.55 pF on the line (1.06 dB, 16 dB return loss, against the pick-off spec's 0.3 dB and 25 dB); with each pad on the line a pick-off costs about 0.21 dB. The flip-flop, clock and monitor taps are not yet so (docs/HANDOFF_ROUTING.md 10.8) |

## Thermal: the heaters and the loop sensors

The zone and its cover are the pod's. This board's own heat and outline are put into the pod's model (sim/thermal.py,
forked) and searched with the pod's search (sim/thermal_layout.py, forked).

**The model on this board.**
- **The plate:** one 80 x 236 mm plate with six copper layers. In4 and the inner fills are cut on the slots' bridges
  (the routing does the same). Since 2026-11-27 (the coordinator's part B) the F.Cu and B.Cu fills are cut there too
  (no-fill rule areas, gen/routes.BRIDGE_LAYERS; the SMA bridges' F.Cu keeps each jack line's CPWG band), and signals
  cross a bridge only on F.Cu or In2, beside In1's whole reference (routes.bridge_signal_layers; the planned supply
  feeds keep their layers). sim/thermal.py takes each bridge's copper from a routed board with $THERMAL_BRIDGES
  (build/la8/long/bridge_copper.py's JSON) instead of its fixed tables.
- **Holes:** all six M3 holes are tied to the drone's frame.
- **No Brain-1:** there is no connector heat path.
- **The digital region's heat by part:**
  - the FPGA 1.5 W, the PHY 0.5 W, the FT2232H 0.3 W;
  - the main buck 1.0 W, the heaters' buck 0.4 W, the 3.3 V buck 0.6 W, the core buck 0.15 W;
  - the SerDes LDOs 0.54 W, the SDRAM 0.15 W.
- **Inside the zone:** about 3.8 W of its own, against the pod's 2.6 W. The extra comes from the delay chip U105
  (0.55 W), the second fan-out (0.35 W) and the monitor sampler (0.265 W).

**Fixed on the way:**
- **Channel B's rows were missing.** The model found 28 critical parts, not 35: the monitor switch U1402, a PE42540 on
  channel B's side of the centre line, was taken as channel B's band switch, so none of B's rows were found. Band
  switches are now those within 6 mm of a channel's switch column.
- **The monitor sampler's 0.265 W** had not been counted.
- **The delay chip's 0.9 W** had been shared evenly with its LDO in the cold end. It is now split: 0.55 W in the zone,
  0.35 W in the cold end.
- **sim/thermal_layout.py** assumed the board starts at y 0. It now takes thermal.BOARD's start (the digital region is
  at negative y).

**What it took** (the coordinator's levers and acceptance, 2026-11-25):

| Step | Result |
|---|---|
| The monitor sampler moved from under the clock section (48.6, 62.5) to mid-zone (49.8, 100.5) | The fan-outs' board spot fell from 85.3-86.1 C to at most 85.0 C (the ADCLK944, LMX2572 and NB7V52M are 85 C ambient parts) |
| The monitor sampler stays powered | Toggling it would move channel B's row ICs by 0.7-1.1 C, switch B2 by 1.08 C and the reference input by 0.8 C, for minutes. Off between snapshots, it would add about 4 C of hot-day range (35.9 to 39.8 C air on one layout) |
| Up to 2.5 W a group (lever 1) | At 2.0 W a group (0.40 A x 5 V, the pod's) every search stopped at 1.75 C lab to prop wash, one group pinned at 2 W. Each string is now five 1.5 ohm 2512s at up to 0.50 A (the set point's divider 6.04 k, the emitter sense a 0.5 W 1206); 9 W cap (2.0 A of +5V_HEAT at 4.5 V, from the heaters' own 5 A buck). Lab to prop wash then reaches 1.19 C with the hot day unscored. **2026-11-27:** the sense is a 0.75 W 1206 (approved). Five 1.2 ohm 2512s at up to 0.60 A, 3.0 W a group (the divider 7.5 k), are opt-in (DRONECHIRP_HEATER=1r2; docs/STACK_8LAYER_PLAN.md 3 item 17, docs/THERMAL.md 11): on 8 layers loops 1-2 reach 2.5 W in prop wash, but the BCP56's Tj and base drive must be fixed first |
| The hot day weighted 0.75 (the acceptance: prop wash within +-1.5 C, the 40 C hot day to about 2.0 C) | Searches that weigh the two equally settle both at 1.8-1.9 C; unscored, the hot day runs to 5-8 C |

**The answer** (sim/thermal_layout.py `--tset 65 --p-min 0 --p-max 2.45 --p-total 9 --hot-weight 0.75`, evaluated as placed,
build/thermal_layout_ecp5.json; gen/heaters_ecp5.py holds the sites):

| | |
|---|---|
| lab to prop wash, 35 critical parts | **1.43 C** (GNSS SAWs 0 -1.43, flip-flop A +1.40, attenuator A -1.38) |
| lab to the 40 C hot day | **1.91 C**, the accepted shortfall (detector B -1.91, switch B1 +1.91, attenuator B -1.86) |
| every loop regulates from .. to (air, flight, cover, within 9 W) | **-1.6 .. 40.0 C** |
| heater power, lab / prop wash / hot day | 1.59 / 6.71 / 0.07 W (prop wash 2.32, 1.71, 1.50, 1.19 W a group) |
| hottest critical part | 83.1 C in the lab, 83.5 C in prop wash, 84.8 C on the hot day (the clock section) |
| one guess changed | a better cover (h 3) 4.20 C, a 50 % leakier one (h 6) 5.53 C, prop wash h 60 3.47 C, the SMAs' path doubled 2.15 C, the 5 V rail at +-5 % 1.92-1.94 C |
| at 66 C instead | prop wash 1.56 C, hot day 2.08 C, hottest 85.0 C: worse, so 65 C stays |
| the firmware's loops (firmware/tools/heater_design.py on this file) | C_k 9.22 J/K, time constants 35-232 s, dead time 2.6-4.1 s; every case settles within 0.004 C |

The loop sensors: U505 (77, 32), U506 (48, 128), U507 (10, 112), U508 (3, 37). The 20 heaters and four pass transistors (BCP56s
until 2026-11-27, now BSP295 MOSFETs on the same footprint) are on the bottom, out of the banks' and stub sections' via
fields and the centre bridge's exit; each one's emitter/source-sense resistor stands by its pin 3 (Q504's past its tab,
where R544 left no room).  Each needs about 10 x 10 mm of drain (tab) pour on B.Cu for its junction (docs/THERMAL.md 11).

![thermal layout](images/ecp5/thermal_layout.png)



## Routing (in progress)

The first campaign (8 seeds, 2026-11-25) was a diagnosis on an earlier placement. Its best seed left 178 nets in
pieces: the digital region, the nets crossing the cold slot and a few RF-block rails. Since then:
- the delay word moved to an I2C expander, taking 14 crossing nets off the bridges;
- the series-resistor rows were re-laid, cutting the digital pads with no fan-out room from 60 to 4;
- the router keeps In3 GND under every In2 50 ohm line.

docs/HANDOFF_ROUTING.md holds the numbers, the recipe and the open items.

**The routing agent (2026-11-25/26).** A first-pass trial harness (31 runs of A/B trials, then full campaigns)
found three settings that pay:
- vias on the FPGA's F.Cu escape ends only;
- In2 cheaper for the slow signals (1.6 for 3.0);
- crowded-pad vias over the whole board;
- then the router's signal vias at the rules' 0.3/0.15 mm.

The best first pass fell from 153-156 to 104. The installed board (c3 seed 1) has 101 nets in pieces and DRC 172
items, 171 of them unconnected. 93 nets failed in every seed of the earlier configuration: their walls are in the plan,
not the order. They are:
- the stacked BGA escape ends;
- the clock section's telemetry under U102;
- the delay chip's corner;
- a few boxed pins.

The next steps are placement and escape-plan work (HANDOFF_ROUTING.md section 8.4), then routing again.

<!-- ROUTING -->

<!-- ROWS -->

## The fork review (docs/PARITY.md X4, 2026-11-25)

Every forked file that the pod changed after the fork (11:16 on 2026-11-25) was compared with this board's copy, hunk by
hunk. Files the pod has not touched since then were left alone.

**Ported:**
- footprints.py: the shield can's silk outline is broken at its six clips (the pod's round-five silk DRC fix).
- parts.py:
  - LCSC_ALT: C77124's minimum order is replaced by C521747, the same LQW18AN20NG00D.
  - The ADL5904 count is now 4 a board.
- sch_heat.py: the heater cap note now says 7.2 W. It has since been raised to 9 W; see "Thermal".
- sch_signal.py: the filter-bank title's bands now read C 650-1875 and D 200-1500.
- sch_control.py: the LDO shunt-drop comment.
- routes.py: pair_lines_by_plan lays each planned pair or tap line on its parts' side.
- mech/cover.scad: the GNSS SMAs' side-wall notches, at this board's two jack positions.

**Skipped:**
- The pod's own parts and wiring:
  - its PTC (this board has the XT30, LM74800 and its own bucks);
  - the Samtec SMT MMCX (all ten here are BWMMCX-KE);
  - the SYZYGY lines and J1 checks;
  - the pod's telemetry parts, sheets and anchors (this board has its own);
  - the pod's SMA input plan (this board's outer entry came first).
- Firmware: the post-fork firmware edits are the firmware agent's and were made in both trees. The pod's DNA files are
  the pod's own.
- tools/pin_audit_config.py, tools/harness_config.py: board-specific. Their common ranges are identical.

**Found on the way, not from the pod:** gen/library.EP_PAD lacked the LM76005, ADS7128 and LM74800 footprints. On the
PCB, the two bucks' and the ADC's exposed pads therefore had no net. They are GND now; the LM74800's stays open, as its
data sheet asks.

**Taken in for the release:**
- tools/net_check.py with this board's paths;
- tools/doc_check.py with this board's claims.

**Done (2026-12-09, the consistency audit):** sim/power_paths.py now has an ECP5 path (`--board ecp5`, the default
here), ported from the pod's RC3 path: +2V5_CML 2.5165 V, the NB7V52M's high-side margin +72.5 mV, the ADCLK944's
low-side margin +105.5 mV. It is not a gate.

## Mass (estimate)

| Item | g | How |
|---|---:|---|
| Bare PCB | about 73 | 80 x 236 mm = 188.8 cm2, 1.6 mm FR-4 at 1.85 g/cm3 (56 g), copper about 15 g (outer layers half filled at 35 um, In1/In4 solid and In2/In3 about 60 % at 17.5 um), mask and finish about 2 g |
| Parts | about 52 | by footprint class from the netlist (1,331 parts, 879 of them 0402): the six SMA jacks about 18 g, the RJ45 with magnetics 7 g, twelve MMCX 6 g, the two IHLP inductors 2 g, the XT30 2 g, the BGA, SDRAM and eMMC about 2 g, the rest about 15 g; solder about 3 g |
| GNSS shield cans (four, clipped on by hand) | about 6 | Harwin S03, about 1.5 g each |
| **Assembled board** | **about 131** | |
| Thermal cover (mech/, two PETG shells) | about 54 | 42.9 cm3 from the STLs, printed solid; foam about 2 g |
| **Flying, with the cover** | **about 187** | without the drone's cables (RG316 about 10 g/m) |

