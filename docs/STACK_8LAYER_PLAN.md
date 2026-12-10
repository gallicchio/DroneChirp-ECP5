# An 8-layer stack for DroneChirp-ECP5: the scoping plan (2026-11-27)

**Status (2026-12-09): the 11-27 scoping record; option C was taken.** The board moved to JLC08161H-7628 the same day
(HANDOFF_ROUTING.md 17; the 8-layer EM library, sim/PATH_MODEL.md 11.15), the owner's screenshots of JLCPCB's stack-up
dialog confirmed the template on 2026-12-01 (section 1.1; DECISIONS B10), and the material is FR4 TG170 with vias in
pads epoxy filled and capped (DECISIONS, Prompt 62). Still open: the price (mfg/price_check_8layer/). The steps of
section 6 were overtaken by the method of 2026-12-01 (HANDOFF_ROUTING.md 18.0, 19.9). Read "today" below as
2026-11-27.

A read-only scoping agent wrote this for the coordinator. **It changed no board, generator or simulation file. It ran no
simulation and no build.** It covers option C. The owner, verbatim (HANDOFF_ROUTING.md 15.2, 09:40): "I'd like to keep
all of the things on the ECP5 board and would rather do D (the second opinion auto router) then C (8 layers and redo 3D
work, which the Costas board may already have done)."

So D (Freerouting on la7_c4's leftovers, HANDOFF 15.2 09:50) comes first. This file is what C costs and how to run it
if D says the board is full on 6 layers.

**Parity note.** tools/parity_manifest.json shares `docs/*.md` by default, so this new file is unclassified until the
coordinator either pushes it to the pod or adds a `forked` rule for it. That's the coordinator's call. This agent may
not edit the manifest.

## 0. In brief

- **Stack:** JLCPCB's **JLC08161H-7628**, the template CostasLink-FMC adopted. The layers:
  - F: parts, RF, signals;
  - In1: GND;
  - **In2: signals**;
  - In3: GND;
  - **In4: the supplies**;
  - **In5: signals**;
  - In6: GND;
  - B: heaters, parts, signals.

  It keeps the same 0.2104 mm of 7628 under F and over B as today's JLC06161H-7628. So every F/B line geometry, and
  every model whose floor is In1, carries over unchanged.
- **Costas's results don't carry over; its stack and method do.** Its only 8-layer EM is an Amphenol 132322 end launch
  at 4.9-6.0 GHz, a part and band this board doesn't use. It has no 8-layer via, stripline, PI or thermal model. What it
  saves is the stack research (re-checked today), its code pattern (gen/stack.py, the openEMS plane list), its 8-layer
  cost handling and two lessons.
- **Nets freed:** about **18-26 of the 37** nets that fail on every la7_c4 seed. That's on top of the 6 long nets that
  rp10's item-4 changes take out on any stack.
  - About 5-13 would remain, mostly the 7 nets walled at their own pins (item 6), which need local fixes on any stack.
  - The gain comes from taking the rails' hops and pours off the signal layers, not from raw capacity. Plan B found no
    cut line near capacity.
  - This is a judgment of ±50 %. Step 4 of §6 measures it in about 3 hours of machine time.
- **Effort:** about **48-74 agent-hours**, about 2-3 calendar days with three agents working in parallel.
  - **Machine time that 8 layers adds:** about 16-27 h of openEMS queue, plus a 3 h routing trial.
  - **Owed on the final copper on any stack:** P29, P30, bank job 3, PI and the circuit reruns.
  - **So don't spend final-copper EM on 6 layers while C is open.**
- **Cost:** **+$20 to +$134 an order of 5 bare boards.**
  - The board model scaled x1.3-1.6 gives +$20-87.
  - The template's fee of 330 / 55, read as CNY as Costas's cost_estimate does, adds about $47.
  - That's 0.6-4.4 % of the order of two assembled boards ($1,516-1,618 each).
  - If the fee is USD, the delta is about +$355-420. A person must read the cart (TO_FETCH).
- **Top three risks:**
  1. D may make C unnecessary.
  2. One 0.5 oz layer carrying every rail may itself crowd in the clock column. Through vias still block every layer,
     so the pin-walled nets stay.
  3. The price, lead time and template are not yet confirmed on JLCPCB's order page.

## 1. Which 8-layer stack

### 1.1 JLCPCB's 8-layer 1.6 mm templates (1 oz outer, 0.5 oz inner)

**Confirmed by JLCPCB itself, 2026-12-01.** The owner's screenshots of the order form's Layer Stackup dialog (8
layers, 1.6 mm, 1 oz outer, 0.5 oz inner) are in docs/images/jlc/. JLC08161H-7628 is offered, and its layers are
exactly as used here: F 0.035, 7628 0.21040, L2 0.0152, core 0.2, L3, 7628 0.21040, L4, core 0.2, L5, 7628 0.21040,
L6, core 0.2, L7, 7628 0.21040, B 0.035, for 1.6028 mm. The dialog marks it (and JLC08161H-3313) "a special stackup,
and it doesn't support economic PCB assembly": the order uses Standard PCBA, which a two-sided board with a BGA and
consigned parts needs anyway. The "No requirement" default (2116 under the outer layers, 0.3 mm cores, 1080 pairs)
has no impedance control. Item B10 is closed. The price is still to be read.

**Source.** CostasLink-FMC docs/research/JLC_8LAYER_STACK.md (read 2026-11-26). It comes from
github.com/kornilovvp/jlcpcb-altium-stackup, `data/jlc_8L_1.6mm_outer1oz_inner0.5oz_templates.json`, a third party's
copy of JLCPCB's impedance calculator.

**Re-read by this agent on 2026-11-27 (WebFetch).** The JLC08161H-7628 record has the same 15 layers and
compressionThickness 1.6028. Its fee fields are fixedFee 330.00 and coefficient 55.00, units not stated. It has no
dielectric constants. JLCPCB's own jlcpcb.com/impedance (fetched today) still lists only the 4- and 6-layer stacks:
7628 prepreg er 4.4, core 4.6.

| template | total, mm | under F (and over B) | fee fields |
|---|---:|---|---|
| JLC08161H-2116 (JLCPCB's default, "No requirement") | 1.5996 | 2116, 0.1164 | 0 / 0 |
| **JLC08161H-7628** | **1.6028** | **7628, 0.2104** | **330 / 55** |
| JLC08161H-2313 / -2313A | 1.5236 / 1.5356 | 2313, 0.0964 | 0 / 0 |
| JLC08161H-3313 | 1.5736 | 3313, 0.0994 | 0 / 0 |
| JLC08161H-1080 / -1080A / -1080C | 1.6348 / 1.6236 / 1.5486 | 1080, 0.0764 | 330/55, 550/110, 0/0 |
| JLC08161H-1080B | 1.6456 | 1080 x 2, 0.1604 | 0 / 0 |
| JLC08161H-2116A / -2116B / -2116C | 1.6096 / 1.5716 / 1.5216 | 2116, 0.1164 (C: 0.1194) | 550/110, 0/0, 0/0 |

- Only **JLC08161H-7628** keeps the 0.2104 mm under F that every 50 ohm width, void, relief and F-layer EM model on this
  board was solved for.
- **The coordinator's 2026-11-26 objection** was that "the community-scraped JLC08161H-7628 file is internally
  inconsistent (6 coppers, 1.16 mm)" (CLAUDE_CODE_CHAT.md, about 11:30). It came from a different copy
  (CLAUDE_PCB.md §5: "one community copy was inconsistent ... the one named there sums right"). The named file has
  8 coppers summing to 1.6028 mm. Its JLC08161H-2116 record confirms the 0.1164 mm of 2116 under F
  (CLAUDE_PCB.md §5, §13) that made the default template unusable.

### 1.2 Costas's choice, and how it was checked

- **Choice:** JLC08161H-7628 (CostasLink-FMC gen/stack.py; DESIGN_NOTES.md 17.5). Its layers:
  - F: parts, 50 ohm lines;
  - In1: GND;
  - In2: signals (the latency striplines);
  - In3: GND;
  - In4: supplies (the switchers' buses and every rail);
  - In5: signals;
  - In6: GND;
  - B: parts, short routes.

  Router layers F, In2, B, In5, plus In4 for the rails. A signal pays a cost of 5.0 to use In4. `COSTASLINK_LAYERS=6`
  still builds the 6-layer board.
- **Why:** on 6 layers its rails were 27 % of the routed length and 35 % of its area, and two signal layers faced each
  other 0.2 mm apart.
- **Its geometries:**
  - 50 ohm CPWG on F: 0.30 / 0.25 mm. That's the 2D finite-difference solve with mask (sim/xsec.py, 49.5-50.6 ohm).
    It was checked against JLCPCB's calculator's 0.345 mm microstrip, within 2 % (sim/rf_lines.py).
  - 50 ohm stripline on In2/In5: 0.15 mm, **by closed form only** (gen/stack.py LINE_W; tools/pair_skew.py uses 7.1
    ps/mm, er 4.5).
  - **No 100 ohm differential geometry on 8 layers.**
- **Vias, antipads, back-drill:**
  - every inner layer is voided under the end launch's pad (gen/launch_geom.VOID_LAYERS = In1-In6);
  - three ground vias down each ground pad;
  - fences 1.2 mm apart along the 5-6 GHz lines only;
  - **no 8-layer via or antipad models, and no back-drill.** Its antipad_*.log runs are 6-layer through-hole SMA
    studies.
- **Its 8-layer EM:** six openEMS runs of the end launch (sim/launch/el8_In1toIn6*.log, 2026-11-26/27), each 36-71
  min on 4.6-5.2 M cells.
  - The 6-layer launch's 1.0 mm taper gave -14.9 dB worst over 4.9-6.0 GHz.
  - A 0.25 mm taper gives -23.1 dB.
  - Void width barely matters: 2.6 mm and 4.0 mm both give -14.5 dB.
- **How it was validated:**
  - the energy-passivity line in each result (|S| sum about 0.98 at 5.8 GHz);
  - a flood-fill check of openEMS's rasterised metal (the trap CLAUDE_PCB.md §14 records);
  - the launch model's lineage: SyzygyRadioDrivers' launch_model.py, validated on that project's V1 and V3 test boards.

  Nothing of CostasLink-FMC is measured yet.

### 1.3 The recommended stack for this board

**JLC08161H-7628, with Costas's layer roles**, applied to this board as follows.

| layer | thickness below it | depth of copper's middle | role here | why |
|---|---|---:|---|---|
| F.Cu 35 um | 7628 0.2104 | 0.018 | parts; the RF CPWG; the DCU pairs; short signals | unchanged from 6 layers: the same dielectric to In1 |
| In1 15.2 um | core 0.2 | 0.253 | **GND, solid, whole across every slot bridge** | the F lines' reference; P29's shield; unchanged role |
| In2 15.2 um | 7628 0.2104 | 0.468 | **signals: the fast inner layer** (DCU/clock pairs, the P30 tunnels, P29 crossings, In2 RF-class lines) | a GND/GND stripline: In1 0.2 above, In3 0.21 below, both solid. Today's In2 references In3's broken fill 0.2 mm down and carries supply pours |
| In3 15.2 um | core 0.2 | 0.694 | **GND, solid** | In2's second reference. The P30 tunnel is then shielded on both sides by planes, not fills |
| In4 15.2 um | 7628 0.2104 | 0.909 | **the supplies:** rail pours (a split plane) and the power hops; signals only at a high cost | moves today's In2/In3 pours and the router-laid hops (the clock column's walls) off every signal layer; 0.2 mm from In3 gives plane capacitance |
| In5 15.2 um | core 0.2 | 1.134 | **signals: slow and long nets** (and secondary pairs over a single rail region) | replaces today's In3, which is the +3V3 pour with 0 tracks in the digital region (Plan B note 2): a real 4th routing layer there |
| In6 15.2 um | 7628 0.2104 | 1.350 | **GND, solid** | B's reference, as In4 is today |
| B.Cu 35 um | | 1.585 | the heaters; parts; signals under a GND fill | unchanged from 6 layers: the same dielectric to its plane |

- **Total:** 1.6028 mm of laminate, against 1.5544 mm for JLC06161H-7628. Both are ordered as 1.6 mm ±10 %.
- **Router:** signal layers F, In2, B, In5 (four, as today, but none carries a pour), plus In4 for the rails.
  - Today's router indices map so the code keeps their meaning: 0 F, 1 In2, 2 B. **Index 3 changes from In3 to In5.**
    In4 is a new index 4 at a high signal cost (Costas: 5.0; a knob from 2 to 5 for slow nets in the digital region).
- **Not recommended:**
  - **F | GND | S | S | S | S | GND | B**, the 2026-11-26 trial's assumed stack (tools/route_l8tree.py). Four signal
    layers face each other with no plane between, which breaks P29/P30's shielding, the In2 rule and the RF classes.
  - **The mirrored F | GND | S | PWR | GND | S | GND | B.** Its GND/GND layer is In5, near B. The P30 tunnels and the
    GNSS crossings are near F, and In2 would face the power plane.
  - **Blind or buried vias** (JLCPCB offers mechanical buried 0.15-0.55 mm and HDI, by its capabilities page fetched
    today): they free via sites, but cost and lead time aren't known. Out of scope.
- **Copper weights:** keep 0.5 oz inner, the template's own; a 1 oz inner build is a different template. **The
  high-current paths stay on the 1 oz outer layers** (S3's rule: the precision feeds preferably on the 35 um outer
  layers). They are:
  - the 5 V entry;
  - the heater strings;
  - the fault-case paths (TPS2121 limits 5.8 A and 4.0 A, the PTC's 3.5 A, at most 40 C by IPC-2152).

  In4 takes the LDO and precision rails and the logic rails.

### 1.4 Impedance geometries by layer (w = width, s = gap to the coplanar fill or between legs, mm)

| layer | 50 ohm | 100 ohm differential | 0.15 mm signal track | status |
|---|---|---|---|---|
| F (over In1, 0.2104) | 0.29 / 0.25 CPWG: 52.7 ohm with mask (em_lib lines.json) | 0.20 / 0.15, the fill 0.35 mm off: 98.1 ohm | 67 ohm | **unchanged:** the same solve |
| F output feed | 0.15 / 0.25, about 70 ohm (S2c's match) | | | unchanged |
| B (over In6, 0.2104) | as F | as F | as F | unchanged (B over In4 today mirrors F) |
| In2 (In1 0.2 above, In3 0.2104 below, b = 0.426) | **about 0.15** (closed form 0.15-0.16 at er 4.4; Costas 0.15). Today 0.22 | **about 0.12-0.13 / 0.15-0.20** (IPC-2141 coupled stripline) | about 50 ohm (today 58) | **to solve** (em_lib xsec.py) |
| In5 (In4 0.2104 above, In6 0.2 below) | as In2 (the mirror image) | as In2 | as In2 | to solve. Its upper reference is the split power plane |
| In2 across a slot bridge with In3 cut | about 0.24 (a buried microstrip over In1 at 0.2). 0.15 mm there is about 62 ohm, about -18 dB at 5 GHz over 3 mm | | | to solve, or keep In3 as a strip under each crossing (§3, item 8) |
| In4 | no controlled impedance (pours) | | | |

- **eps_eff on the inner layers:** about er, 4.3-4.4 at GHz, on In2 and In5 as on today's In2/In3. F/B stay at 3.15-3.28
  with mask.
- **The 0.2 mm cores' glass style and er are not in the template's record.** Carry 4.36 ±0.2 in the line Monte Carlo
  until the order page or JLCPCB says.
- **The fab minimum** (capabilities page, fetched today) is 0.09 / 0.09 mm on multilayer boards, so 0.12 / 0.15 pairs
  are buildable.
- **Through an In1 relief or void, a pad now sees In2 0.2 mm deeper** (0.41 mm from F, not 0.61). Costas found the
  same in sim/aslaid/extract.py. Every relief window, the GNSS SMA voids and extract_rf's under-the-pad table change.

### 1.5 Do Costas's stack and EM results carry over directly?

- **The stack: yes, directly.** It's the same template, re-read today. On this board the F/B line widths, the voids'
  F-layer shapes, every F-layer part model (0402/0603 lands, LFCG/LFCV, PE43711, PE42540, the 1 k taps, SMT MMCX) and
  every region model with a PEC floor at In1 stand unchanged (em_lib README §2: "Where In1 is solid under the window,
  a PEC floor at In1").
- **The EM results: no.**
  - Costas's 8-layer EM is one end launch (Amphenol 132322, 4.9-6.0 GHz).
  - This board's RF jacks are through-hole BWSMA-KWE-Z001 and BWMMCX-KE, judged only in their bands: the transmit rows
    to 1.875 GHz, the GNSS at 1.16-1.61 GHz. It has no end launches.
  - Costas has no 8-layer via, stripline, PI, cavity or thermal result to borrow.
  - The single transferable EM finding: once the inner planes are voided, the geometry over In1 next to the void (its
    taper) dominates. That's a method note for this board's launch runs, not a number.

## 2. Routing capacity gained

### 2.1 The evidence

- **The 8-layer trial of 2026-11-26** (HANDOFF 13.3; tools/route_l8tree.py): the same code, settings and placement.
  - First pass: 109 / 105 / 108 nets in pieces against 146 / 142 / 155 on 6 layers, -27 % on every seed.
  - Its stack wasn't this one (In2-In5 all signals, pours unchanged, no fill on the new layers). It measured the first
    pass only.
- **Plan B's cut lines** (build/la7/planb/table.md note 2): no cut line is near capacity (55 mm or more free a layer at
  y -30). The failures are local:
  - 19 walled at their own pins;
  - 19 churning in a few pockets;
  - 16 long nets out of search budget.

  So the gain from 8 layers is local: walls and pockets that the pours and hops make. Raw capacity isn't short.
- **What the walls are made of** (HANDOFF 15.2):
  - **The clock column's +3V3_PLL / +3V3_RF / +3V3_DLY hops.** "Every local fix there ... sent one of these router-laid
    hops another way and split a neighbour."
  - U104's outputs, fenced by J106, DCLK_VINM's route, +5V_HEAT's 1.0 mm B trunk and the +3V3_PLL hop.
  - In3 is the +3V3 pour in the digital region and carries no tracks there.

  On the recommended stack, all of that copper is on In4.
- **CostasLink-FMC** went from 17 of 433 nets in pieces on 6 layers (trialW2) to 1 of 433 on 8 (trialX5, DESIGN_NOTES
  17.6-17.8). Other fixes landed between the two runs, so it isn't a clean A/B, but the rails were what moved.

### 2.2 Where each leftover cluster would go

| cluster (HANDOFF 15.2) | what walls it on 6 layers | on 8 layers |
|---|---|---|
| **Clock column** (17: 4 rails, 6 long nets, 5 pair legs, U102-CPout, DCLK_DECL) | the router-laid rail hops and their re-routes; the pairs PAIR_OUTER on crowded F/B | each rail becomes a via at the pin to its In4 pour, and the hops vanish from F/In2/In3/B. DLY_IN/OUT, U104-IN1 and SQ go on In2 as coupled pairs (GND/GND, IN2_RULE moot); locals on F/B; long nets on In5 |
| **U104 outputs** (OUT0_P/N, OUT3_P 67-70 mm, OUT1_N 78 mm) | J106's barrel, DCLK_VINM round U104's NE corner, +5V_HEAT's B trunk at x 53.2, +3V3_PLL's 0.6 mm hop, VAC_REF0's via | the +3V3_PLL hop to In4. +5V_HEAT's trunk to an In4 pour if dc.py/IPC allow (about 2 A on 0.5 oz needs a few mm), else it stays on B. The pairs drop at the pins to In2 (P29 allows inner layers under solid GND) with return vias, and run south on In2/In5 |
| **The cold-slot corridor** (item 3: PMCU_NRST, GNSS_EN and the long nets that cross) | not capacity (the centre bridge has 14-18 mm free a layer): search order and budget | a planned corridor on In2 across the centre bridge, with In3 kept as a strip under it (or on F). In5 brings the nets up to the slot from both sides. In5 doesn't cross bridges (§3, item 8) |
| **The long nets** (11: TRIG_OUT 173, USB_CC2 194, MON_SEL 145, PMCU_NRST 126, ALERT_N 114, TELEM_5V 78, ADC_FTUNE 63, GNSS_EN 62, R520-Pad2 60, REFBUF_SEL 44, DET_B 38 mm) | out of budget or walled far from their pads | rp10's item 4 removes or shortens 6 on any stack (A1, M1, F1, T1, C2, TRIG to the NW pocket). The other 5 get In5, an almost empty layer across the digital region and the zone, plus a pour-free In2 |
| **GNSS strip** (5: G1_INJN, DCLK_DECLR, U201-CLK pin-walled; GNSS_EN, R520-Pad2 long) | P29/P30 zones, pads | P29 crossings on In2 (GND above and below) or In5 (under three GND planes) at 60 degrees or more; the pin-walled three still need local fixes |
| **E face, USB, power chain** (+5V, HMUX_OV2, REF_MON_N, USB_DM_F, +1V8_FTDI, VBUS_S, +2V5_CML, GND) | rails and pin walls | the rails go to In4, GND to the three planes; HMUX_OV2, USB_DM_F and VBUS_S (item 6) stay local |

### 2.3 The 37 always-failing nets (build/la8/kinds_c4.json, in pieces on all three la7_c4 seeds), and the estimate

| kind (kinds.py) | nets | taken on any stack by rp10's item 4 | what 8 layers change | freed by 8 layers |
|---|---|---|---|---|
| R, rails (8) | +5V, GND, +1V8_FTDI, +2V5_SMP, +3V3, +3V3_DLY, +3V3_RF, +2V5_CML | | a dedicated power layer and three GND planes: a via per pin, no hop to lay | **7-8** |
| Pr, pair legs (10) | DLY_IN_P, DLY_OUT_P, U104-IN1_P/N, SQ_N (clock column); U104-OUT0_P/N, OUT3_P, OUT1_N; REF_MON_N | | the hops gone; the pairs allowed on a GND/GND In2 | **6-9** (clock column 4-5, U104 2-4, REF_MON_N 0-1) |
| L, long (11) | TRIG_OUT, USB_CC2, TELEM_5V, ADC_FTUNE, ALERT_N, MON_SEL; GNSS_EN, R520-Pad2, DET_B, PMCU_NRST, REFBUF_SEL | **6** (the first six) | In5 and a pour-free In2 for the other five | **3-5** |
| P, pin-walled (7) | HMUX_OV2, DCLK_DECLR, G1_INJN, U201-CLK, USB_DM_F, VBUS_S, U102-CPout | | a through via blocks every layer, so only walls made of hops or pours lift (CPout: the clock column's hops; VBUS_S: the power chain's) | **1-3** |
| C, churn (1) | DCLK_DECL | | the clock column clears | **1** |
| **total 37** | | **6** | | **18-26** |

- **Left after both:** about 5-13 nets, mostly item 6's pin-walled nets, which need local fixes on any stack.
- **It's judgment, not routed (±50 %).** Some of it overlaps the hops helper's work on 6 layers (it reported CPout and
  SQ_N joined with planned hops). Whatever it joins on 6 layers is not a gain of 8.
- **§6 step 4 measures this** for one seed in about 3 hours of machine time before anything else is committed.

## 3. What must be redone, item by item

- **Machine** is openEMS queue time (one job at a time, 7-8 threads, the measured rates of em_lib README §5.1 and
  PATH_MODEL.md 11.x) or the router's wall time.
- **Owed** marks work that the final copper needs on any stack. Doing it once, on 8 layers, costs nothing extra; doing
  it on 6 layers first would be thrown away.

| # | item | what changes on 8 layers | machine | agent | owed anyway | Costas saves |
|---|---|---|---|---|---|---|
| 1 | **2D line library** (em_lib xsec.py/lines.py, rf_lines STACK8, rfl_check) | new: In2 and In5 at 50 ohm, 100 ohm pairs, 0.15 mm tracks, the bridge case, pads over an In1 relief. Confirm F/B CPWG and pair unchanged | 15-30 min | 2-3 h | no | the stack's numbers; 0.15 mm as a starting width |
| 2a | **RF launches: the SMAs** (BWSMA-KWE-Z001: TX J201/J301, GNSS J701/J801; em_lib launch_sma.py) | the barrel passes 8 layers; voids on In1-In6 and B; the spec is in band only. 6 layers as built: TX -22.7 dB over 0.25-1.875 GHz, GNSS 0.02 dB of mismatch with voids. Expect a pass with margin | 4-6 runs, 20-45 min each: **2-4 h** | 2-3 h | no | the 8-layer plane and slab list (launch_fmc.py) as a pattern; el8's numbers do not apply |
| 2b | **The MMCXs** (BWMMCX-KE through-hole pick-off, open and terminated; footprints_em taps) | the barrel through 8 layers. The SMT MMCX and the 1 k taps over In1 carry over | 1-2 runs: **1-2 h** | 1 h | no | none |
| 2c | **End launches** | none on this board | 0 | 0 | | |
| 3 | **Via models and their fits** (via_models.py; the f2in2 / f2b / b2in2 compact fits; diff_bga) | new cases: F-In2 as built and with antipads on every plane past the span (In3-In6, B), F-In5, B-In5, B-In2, F-B; the DCU BGA escape pair | 8-10 cases of 20-30 min, plus diff_bga's 4 excitations: **4-7 h** | 3-4 h | no | none (Costas has no via models) |
| 4a | **P29 EM** (TX lanes into the GNSS inputs; strip_iso p5/p6 per lane) | the stack config in strip_iso/em_region; crossings on In2 (GND/GND) or In5 | 2 lanes x 1-2 excitations, 3-4 h each: 6-16 h | 2-3 h | **yes** (the ECP5's P29 EM waits for its routed board) | none |
| 4b | **P30 EM with the VT rule** (gnss_e5 / gnss1_e5, `--nb7`, excitation 3, the L1 pulse) | each tunnel on In2 between solid In1 and In3; "fenced In1-In3" holds by construction. The VT plans' inner legs move: R712's 5.0 mm +2V5_SMP leg on In3 goes to In4. Expected equal or better (lane 1 107.7 dB, lane 0 111.0 dB today, against 95) | **a pre-check on 8-layer planned copper:** 2 runs of 3-5 h, about 5 h if run together. The final run is owed | 3-4 h | final run **yes**; the pre-check is extra | none |
| 5 | **bank_leak's filter banks** (the ECP5's job 3) | the region models sit on F over a PEC floor at In1, so they are stack-independent where In1 is solid under the window. Check that no row dives to In2 | 0 extra | 0.5 h | **yes** (job 3 hasn't run on the ECP5) | none |
| 6 | **Tap branches** (tap_branches.py, P27) | the F lines and EM pad capacitances are unchanged; L_VIA_F2IN2 (0.26 nH / 0.29 pF, the 6-layer fit) is replaced from item 3 | minutes | 1 h | partly | none |
| 7 | **Output match** (output_match.py, S2c) | the F feed (0.15 mm, 7.7 mm) is unchanged; the launch's S-parameters come from item 2a | minutes | 0.5-1 h | yes | none |
| 8 | **Thermal** (sim/thermal.py sheet() and BRIDGES; thermal_timing; the bridge_copper copy) | two more 15.2 um layers (sheet() gets l7/l8); each bridge's layers: In1 whole, then either In3 as a strip under each In2 crossing or In2 widened to about 0.24 mm across the 3 mm slot; In4's power feeds only on the centre bridge; In5 and In6 cut | seconds a run (6 s); hours only if the heaters are searched again | 2-4 h | yes (rejudged with the board's copper) | none (Costas has no heated zone) |
| 9 | **PI** (sim/pi stack.py, cases_ecp5, dc.py, pdn.py, cavity.py, jitter.py) | power moves from the In2/In3 pours to an In4 plane, with about 20 pF/cm2 to In3 at 0.2 mm; new cavities (In1-In3 GND/GND, In3-In4, In4-In6); antipads in the power pours | under 1 h | 3-5 h | **yes** | none |
| 10 | **pair_skew's eps_eff by layer** | the inner layers stay stripline (eps_eff 4.4, range 4.2-4.7) and F/B stay at 3.15; only the layer sets change (In5 inner, In3 no longer a signal layer) | seconds | 0.5-1 h | | none |
| 11 | **Planned copper** (revb_plan and the placement-keyed plans) | W_RF_IN2 0.22 becomes about 0.15. Every planned In3 run moves: refclk_cross's crossovers, R712's leg, G1_VT's R810.2 escape, the p30_escapes. The hop plans (make_hop_plan, CCOL_ESC's ADC_FTUNE via) become In4 pours. Bridge rule areas per layer. The P30 tunnels stay on In2 (width only). Placement unchanged: the pl_tap lineage stands | planned builds of 2-3 min, about 1 h | 8-12 h | | none |
| 12 | **The router's layer lists and via bans** (gen/ and the tools) | a gen/stack.py on Costas's pattern, with DRONECHIRP_LAYERS=6 keeping today's board. Changes: router/routing LAYERS and DIR_PENALTY; routes' layer costs (the rails to In4); FAST_VIA_BAN, in2_via_bans, EARLY_IN2_BAN; IN2_RULE (In3 becomes solid GND, so only its foreign-via part remains); P29 zones' inner layers; BRIDGE_LAYERS; dig_pours and power_stages/hops to In4 pours (Costas's tools/rail_pours.py); antipads' GND_LAYERS/STACK; gndfinal; tune; tidy; bga's exits (In2/In5); board.STACKUP and SetCopperLayerCount(8); project.py's per-layer DRU widths. **Tools to audit for hard-coded layer lists:** launch_check (--in2, --gnss-keepout, --return-vias, the voids), kinds.py, bridge_copper.py, pin_walls, route_view, net_path | a trial (first pass plus negotiation) of about 3 h; a 3-seed campaign of 5-6 h wall (+25-50 % on 6 layers) | 12-20 h | | gen/stack.py's structure, the layer-cost tables, rail_pours.py, and the lesson that a tool listing layers by name misses the new ones (Costas's fastpath_lengths missed In5: DESIGN_NOTES 17.8) |
| 13 | **Cover and enclosure** (mech/) | 1.6028 against 1.5544 mm of laminate (+0.05), both ordered as 1.6 ±10 %; board.scad's T = 1.6 stands; the right-angle through-hole jacks don't clamp the edge; the board gains 3-4 g of copper | minutes (renders) | 0.5 h | | none |
| 14 | **Manufacturing files and cost** (mfg/make_release, cost_estimate, launch_check's gerber parser) | gerbers for In1-In6. The order note: 8 layers, 1.6 mm, impedance control, JLC08161H-7628, ENIG, POFV (JLCPCB's default at 6+ layers). Set PCB_LAYERS = 8 with the factor and the template fee | minutes | 2-3 h | | cost_estimate's 8-layer handling |
| 15 | **Shared code, per-board stack** (parity: sim/rf_lines, em_lib, em_region, pi/stack, extract_rf/path_model, clock_paths, tap_branches, pair_skew, launch_check) | one stack table per board, selected as pair_skew's PAIRS_BY_BOARD is. **The pod's outputs must come out byte-identical** | minutes (regression) | 3-5 h | | none |
| 16 | **Circuit reruns** (path_model, tx_path_12g, as_laid_rows/X3, serdes_eye, clock_paths, gnss_chain, section_12g) | on the 8-layer line and via library | 1-2 h | 2-3 h | **yes** | none |
| 17 | **Heater strings, 3.0 W a group** (coordinator, 2026-11-27, from Layout agent 9's loop check; part of the C package, not before C is decided) | on 8 layers loops 1-2 sit at 2.5 W in prop wash (the zone 2.2 C low at worst; HANDOFF 16.2). Change each string from 5 x 1.5 ohm to **5 x 1.2 ohm 2512s** (0.60 A full scale, 3.0 W a group, 0.43 W a resistor; the string alone would pass about 0.68 A at 5.0 V. Held until the BCP56's Tj at its peak, I = V/2R, and the base drive at hFE min 25 are shown: coordinator, 2026-11-27); HEATER_GROUP_MAX_MW 3000, HEATER_FS_MA_AT_3V3 600, the set-point divider's gain (config.h, gen/sch_heat.py), firmware make test and tools/heater_design.py to match; thermal_layout's I_MAX/R_STRING. Check the 2512's rating and stock (today's FRC2512F1R50TS, C2934054, is a 1 W part; a 1.2 ohm in the same family) and that the total stays under P17's 9 W cap (8.5-8.7 W at 3.0 W a group in the loop check: build/la9/thermal/loops8*.txt). Preferred to rebalancing the heaters' placement | seconds (thermal) | 2-3 h | | none |

**Totals:**
- **Agent effort:** 48-74 h. Spread over three agents (layout: items 11-14; simulation: 1-7 and 16; PI/thermal/parity: 8-10
  and 15), that's about 2-3 calendar days.
- **Machine time that 8 layers adds:** about 16-27 h of openEMS queue (items 1, 2, 3 and 4b's pre-check), plus the 3 h
  routing trial.
- **Owed on any stack:** items 4a, 4b's final run, 5, 9 and 16, about 20-35 h, plus the campaign.

**What Costas's work saves:**
- about a day of stack research, now settled;
- the generator's stack-module pattern and layer-cost tables (a few hours of items 12 and 14);
- the openEMS plane list;
- two lessons: re-solve any launch that voids inner layers, and audit every tool for layer lists.

**It saves no simulation run.**

## 4. Parity impact on the pod

**The pod stays on 6 layers.** RC2's scope is frozen and none of its copper or results change. The fork is in what the
two boards share.

**Shared code (sim/* and tools/*)**
- These become stack-parametric, one shared module with a per-board stack (PARITY rule 4: shared logic, per-board
  configuration). They are not forked:
  - sim/rf_lines.py (STACK6 becomes STACK6 plus STACK8; IN2_W per board; RF_W and RF_GAP unchanged);
  - em_lib/xsec.py, lines.py, via_models.py, launch_sma.py, em3d.py and board_geom.py;
  - em_region.py, em_region/p30_diag.py and strip_iso;
  - pi/stack.py and pi/geom.py;
  - extract_rf.py and path_model.py (the under-the-pad table);
  - clock_paths.py;
  - tap_branches.py (L_VIA_F2IN2 per board);
  - pair_skew.py (the layer sets);
  - tools/launch_check.py (11 inner-layer references).
- sim/thermal* is already forked, so items 8's changes stay in the ECP5's copy.

**Shared results**
- em_lib's data (lines.json, the via fits, launch_sma's results) is "built once and used by both" (SIMULATION_PLAN.md
  §0) and is copied from the pod to the ECP5 after every analysis.
- On 8 layers the ECP5's line, via and launch files are its own, under board-named files. The pod's stand for the pod.

**Shared documents: text that names a layer**
- SIMULATION_PLAN.md §0 ("Both boards now use the same stack") and §1's geometry list.
- §5's rules:
  - P29: "a crossing only on In2/In3 under solid In1". On 8 layers: an inner layer with solid ground between it and F.
  - P30: "fenced In1-In3".
  - P26: the stitching of the fills "on In2/In3/In4".
  - S3: "the cavity between In1 and the In3/In4 fills".
- THERMAL.md's ECP5 sections.

Each rule keeps its intent and numbers. Only the layer names become per board. The coordinator owns these files.

**Parity items**

| id | forks? | why |
|---|---|---|
| P14, X3 | the method stays shared; the extraction's stack forks | each board's rows are refitted as laid on its own copper anyway |
| P25 | no | the rules stand; on 8 layers the power sits on a plane |
| P26 | the text forks | stitching rule and the fills' layer names |
| P27 | the numbers fork | the via fit |
| P29, P30 | the text forks | layer names; the specs (59 / 95 dB) and the VT rule's intent are unchanged |
| P22 (harness), external interfaces, P28 | no | |

**A new parity item** (proposed, the coordinator's to number): "each board's stack-up, and the shared sim/tools read
it per board", with the pod's byte-identical regression as its gate.

**What doesn't fork:**
- the F/B line geometry (CPWG 0.29/0.25, the DCU pair 0.20/0.15, the 0.15 mm output feed);
- the SMA and MMCX parts and lands;
- every F-layer part model;
- the rows;
- every spec's number.

## 5. Risks and open questions for the owner

**Risks**

1. **D may answer it.** If Freerouting routes most of the 37 over our locked copper on 6 layers, the router was the
   bottleneck. 8 layers would then buy margin, not completion.
2. **The power layer can crowd too.** About 15 rails share one 0.5 oz layer, densest in the clock column. A through
   via still blocks all eight layers, so the 7 pin-walled nets stay. If In4 fragments there, the walls move rather than
   vanish. The routing trial (step 4) shows it.
3. **The price, lead time and template aren't confirmed.**
   - The fee fields read 330 / 55 with no units.
   - JLCPCB's pages fetched today give no 8-layer price or build time; /multi-layer-pcb is 404.
   - The template is a third party's copy. The 0.2 mm cores' glass and er are not in it.
   - JLCPCB changes templates from time to time.
4. **In5's upper reference is a split power plane.** Fast nets stay on F/In2, or the gain shrinks.
5. **The bridges.**
   - An In2 crossing needs ground under it across the 3 mm slot. That's either In3 kept as a strip, which costs heat, or
     a width step, which costs return loss.
   - P2f has about 1.0 ps of margin today (3.57 against 4.6 ps with the bridge rule areas).
   - The 2026-11-26 estimate for 8 layers was one heater loop +0.17 to +0.32 W and the spread 0.7-1.0 C better.
6. **The pod.** Making shared code stack-parametric could disturb the pod's frozen results. The byte-identical
   regression is the gate.
7. **Runtime.** A campaign takes 25-50 % longer with a fifth router layer.

**The upside, for balance**
- The +3V3_PLL 1 % waiver and +2V5_CML's remote-sense constraint ("no room for wider copper under the flip-flop row")
  may go away.
- P30's tunnels get solid ground on both sides.
- The In2 rule and the --in2 gate get simpler: In3 is a plane, not other nets' copper.

**Open questions for the owner**
- (a) Is up to about $135 more an order of 5 bare boards acceptable, and perhaps a day or two more build time (unread)?
- (b) Keep the pod on 6 layers? Recommended: yes. The two boards' stacks then fork.
- (c) No blind or buried vias, no back-drill?
  - Back-drill is available at JLCPCB on 4-32 layers of 0.8 mm or more, but not needed. An F-In2 via's stub is about
    1.13 mm, a quarter wave near 32 GHz.
  - Blind and buried vias would cost more, by an amount not known.
- (d) Is the order still 5 boards with 2 assembled?

**What would make 8 layers not worth it**
- D gets the 6-layer board to about 10 or fewer nets, each fixable locally.
- The trial frees fewer than about 15 of the 37.
- The cart shows more than about +$300 an order, or a week or more of extra lead time.
- P2f fails the 4.6 ps gate with every bridge option.

## 6. The execution plan, cheapest high-information checks first

0. **D's result** (running). Read it with kinds.py:
   - if it leaves 10 or fewer nets, each fixable locally, report to the owner and stop here;
   - otherwise go on.
   - **Hold the final-copper EM** (P29, P30's final, bank job 3) and the release's PI until C is decided.
1. **A person reads the cart (10 min, TO_FETCH).**
   - JLCPCB's order page: 8 layers, 1.6 mm, impedance control, JLC08161H-7628, 80 x 235.5 mm, ENIG, 5 pcs.
   - Screenshot the Layer Stackup dialog and compare it with §1.1.
   - Note the price and build time, then the same with 6 layers for the delta.
   - **Stop** if the template is gone or the delta is past (a).
2. **2D solves on the 8-layer stack** (item 1; agent 1-2 h, machine about 15 min). They give:
   - In2/In5's 50 ohm and 100 ohm widths;
   - the bridge case;
   - the In1-relief pads;
   - a check that F/B come out unchanged.
3. **Thermal** (item 8's model only; agent 2-3 h, machine minutes). thermal_timing with the 8-layer sheet() and both
   bridge options gives P2f, P3 and P4. **Stop** if P2f is over 4.6 ps with both options.
4. **The routing trial** (agent 4-6 h, machine about 3 h).
   - Adapt tools/route_l8tree.py to §1.3: In3 GND, In4 the rails as pours, router F/In2/B/In5 plus In4.
   - Run it on the newest frozen tree and placement (pl_tap13+ with frozen_hw_rp10), one seed, first pass plus
     negotiation.
   - Classify with kinds.py and compare against la7_c5's same seed on 6 layers.
   - It needs no RF re-verification: it's a trial.
   - **Stop** if it frees fewer than about 15 of the 37, or shows In4 walls.
5. **The owner decides** on steps 0-4's numbers.
6. **Shared code made stack-parametric** (item 15) before any 8-layer EM, with the pod's outputs byte-identical. Also:
   - copy docs/research/JLC_8LAYER_STACK.md here, with today's re-check;
   - propose the parity item.
7. **The generator and planned copper** (items 12 and 11), behind DRONECHIRP_LAYERS=8. Gate the planned build with
   pcb_check, launch_check's rewritten --in2 / --gnss-keepout / --return-vias, dc.py, the branch rule and thermal.
8. **The EM library on 8 layers** (items 2a, 2b and 3) in the queue while step 7 runs.
9. **P30 pre-check on the 8-layer planned copper** (item 4b), both lanes at once, against 95 dB.
10. **The full campaign,** 3 seeds; gates.sh, kinds.py, DRC, pair_skew.
11. **The final-copper simulations,** on 8 layers only:
    - P29 and P30;
    - bank job 3;
    - the stub section;
    - the tap, output, clock, SerDes and GNSS-chain circuits;
    - the PI (dc, pdn, cavity, jitter);
    - thermal with the board's bridge copper;
    - pair_skew.
12. **The release:**
    - item 14: 8-layer gerbers, the order note, cost_estimate;
    - item 13's renders;
    - parity_check;
    - the shared documents' layer-name edits (§4), by the coordinator.

## 7. Sources read

**CostasLink-FMC (read only)**
- docs/research/JLC_8LAYER_STACK.md
- docs/DESIGN_NOTES.md 17.3-17.8
- gen/stack.py, gen/launch_geom.py, gen/netclass.py
- sim/launch/endlaunch.py, launch_fmc.py, el8_*.log, antipad_*.log
- sim/xsec.py, xsec_result.json, rf_lines.py, aslaid/extract.py
- mfg/cost_estimate.py
- docs/SIMULATION_PLAN.md row 2b

**This repo**
- docs/SIMULATION_PLAN.md §0-5
- docs/PARITY.md (identical in the pod), docs/parity_status.json (both boards)
- docs/HANDOFF_ROUTING.md 11.1, 13.3-13.4, 14, 15
- docs/THERMAL.md §0, §1, §8
- sim/PATH_MODEL.md 11.9-11.14
- sim/em_lib/README.md
- sim/thermal.py, sim/pi/stack.py
- gen/board.py, router.py, routing.py, revb_plan.py, antipads.py, rf_launch.py, project.py, outline.py
- tools/route_l8tree.py, tools/parity_manifest.json
- build/la7/planb/table.md, build/la8/kinds_c4.json
- mfg/cost_estimate.py, gen/board_info.py, mech/board.scad
- README.md (cost)

**Elsewhere**
- ~/OpticsPCBs/CLAUDE_PCB.md §5, §13, §14 and §45
- Fetched 2026-11-27, no personal or project details sent:
  - the kornilovvp GitHub data file;
  - jlcpcb.com/capabilities/pcb-capabilities;
  - jlcpcb.com/impedance;
  - jlcpcb.com/multi-layer-pcb (404).
