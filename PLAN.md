# DroneChirp-ECP5: the plan

The second build of the drone calibration transmitter, beside DroneChirp-TXR (the Brain-1 SYZYGY pod, rev B), started
2026-11-25. When both are done they are compared on price, capability, mass, robustness and the rest (Prompt 39). This
file is the design's specification. Every agent building it works from it, and every deviation is written back into it.

## 1. Jason's decisions (2026-11-25; DroneChirp-TXR/CLAUDE_CODE_CHAT.md Prompts 22, 38, 39)

**Why an ECP5 board:** "it might be more robust on a drone than a Brain-1 and Syzygy connector. It would be a
modification of $HOME/ECP5-2ADC-2DAC/ but with a higher current voltage regulator and an ECP5 with a transceiver."
Now that the 40-week lead time is gone: "pursue that in parallel with the Brain-1. Take that board and its firmware all
the way to completion."

| question | answer |
|---|---|
| architecture | **one board, no SYZYGY:** the ECP5-5G, its memory, Ethernet and USB, and the rev B pod's circuits together, powered from the drone |
| FPGA | **LFE5UM5G-45F-8BG381C** (Mouser 135 in stock, $92.50). The footprint also takes the -25F-8BG381C (Digi-Key 90, $46), with 2 SerDes channels instead of 4 |
| line rate | **5 Gb/s** (the ECP5-5G's top; the Brain-1 runs 3.75 Gb/s) |
| software | **bare-metal LiteX on a VexRiscv, plus Ethernet** (UDP control; the GNSS baseband recorded to a microSD on the board, section 10: there is no companion computer); boots from flash |
| kept from the pod | the STM32G071 pMCU and its tested firmware (heaters, PLL, attenuators, row switches, telemetry), so the heater safety does not depend on the FPGA being configured |

"I expect you to spend all day getting both boards right, reusing code that makes sense to reuse and independently
optimizing things that make sense to independently optimize."

## 2. What is reused, and from where

| from | what | how |
|---|---|---|
| ~/pcbs/DroneChirp-TXR (rev B, routed 2026-11-25) | the generator (gen/: schematic sheets, parts, footprints, placement, router, board writer), tools/, mfg/ (release, cost), sim/ (filters, thermal, patterns, path model), firmware/ (pMCU) | fork. The pod's sheets carry over: sch_signal (clock, flip-flops, RX muxes), sch_bands (rows A-D: A-1, B-1, C-7, D-7), sch_gnss, sch_heat, sch_control. The SYZYGY connector and its DNA go |
| ~/pcbs/ECP5-2ADC-2DAC (rev A, built and brought up) | the ECP5 sheets: sheet_fpga (FPGA, SDRAM W9825G6KH, flash W25Q128JV, clocks), sheet_power (TLV62569 bucks, TPS7A20/LP5907 LDOs), sheet_eth (RTL8211F-CG, RJ45), sheet_usb (FT2232H: JTAG and serial); gen/fpga.py and lpf.py (pin tables, LPF); pcb/escape.py and pinswap.py (BGA escape, pin swaps); gateware/litex (the LiteX platform and target) | port into the fork. **Fix rev A's faults** (its bringup/REVB.md): the FT2232H's VCCIO pins on 3.3 V, USB D+/D- not swapped, Pmods mirrored (Pmods not needed here), and anything else REVB.md lists that touches a reused sheet |
| Trellis (oss-cad-suite, share/trellis/database/ECP5/LFE5UM5G-45F/iodb.json) | the 45F's CABGA381 pin list | for the pin tables, with Lattice's pinout file if one is in datasheets/ |
| LiteX (~/tmp/ecp5-2adc-2dac-tutorial/tools/litex: litex, migen, liteeth, litedram, liteiclink, litespi, litei2c) | SoC, Ethernet, SDRAM, the ECP5 SerDes wrapper (liteiclink.serdes.serdes_ecp5) | gateware |

**Dropped from ECP5-2ADC-2DAC:** the ADCs and DACs and their front ends, the LED driver and photodiode receiver, the noise
source, HDMI, the Pmods, the second (FPGA) USB-C, microSD, the Si5351, and its clock in/out SMAs.

**Dropped from the pod:** the SYZYGY connector, R_GA and the DNA's power-up rules. The pMCU's I2C goes to the FPGA, which
replaces the Brain-1 as I2C master.

## 3. The board

### 3.1 FPGA (LFE5UM5G-45F-8BG381C)

**SerDes, DCU0** (the -25F has only this one):
- **ch0 TX -> flip-flop A, ch1 TX -> flip-flop B,** AC-coupled at the flip-flops, as the pod does.
- **ch0 RX <- RX mux U711, ch1 RX <- U811:** loopback taps or the GNSS samplers.
  - The pod's HD3SS3212 muxes were DC-coupled into the GTP's termination. **The ECP5 needs AC coupling for 5 Gb/s**
    (the PolarFire lesson, docs/research/MODULES_COMPARED.md), so put 100 nF after each mux.
  - Bias the mux's own side as its data sheet asks, without the GTP's termination.
- **REFCLK** (REFCLKP/N_D0) from the LMK1D1204, as on the pod.

**Reference clock and line-rate arithmetic:** 5 Gb/s = refclk x the DCU's multiplier (TN-02206 Table 8.1; 50-320 MHz
refclk; x8, x10, x16, x20, x25).
- **Candidate:** LMX2572 RFoutA = 5.000 GHz, its VCO direct, to the ADCLK944, the flip-flops and the samplers. RFoutB =
  5000/16 = **312.5 MHz** (CHDIV 16), with the DCU at x16.
  - Or 250 MHz x 20, if the LMX2572's SYSREF divider can make it with the delay control the pod uses (0-200 steps of
    about 5 ps, to align TX data with the flip-flop clock).
  - **Settled 2026-11-25 by the coordinator:** RFoutA = VCO direct at 5.000 GHz; **RFoutB = CHDIV 16 = 312.5 MHz;
    DCU x16.**
    - **Why not SYSREF:** the pod's delay-controlled output (SYSREF, 5 ps steps) makes fVCO / (4 x PRE x DIV), with PRE
      1, 2 or 4, DIV even and at least 4, and the Post-SR input under 2300 MHz (LMX2572 data sheet, Eq. 7 and Table 141).
      At 5 GHz that gives no ECP5 refclk (312.5, 250 and 200 MHz all fail).
    - **The phase:** SYNC makes the CHDIV phase deterministic. The pod's PIN_PLL_SYNC drives it.
    - **Alignment** of the GT data in the flip-flop's eye moves to an **MC100EP196B programmable delay** (10 ps steps,
      about 2.5-13 ns; JLCPCB C897392, 29 in stock, $14.49), between RFoutB and the LMK1D1204.
      - **The FPGA sets its 10-bit word and latch** (the pMCU has no free pins). The gateware centres the eye by
        sweeping it against the loopback tap.
      - Its drift moves only where the data sits in the 200 ps eye, not the output timing. That is set by the
        flip-flop clock, RFoutA.
    - **The alternative, not taken:** at 4.6 Gb/s or below, PRE = 1 and DIV = 4 give fVCO/16 from SYSREF, x16, and keep
      the pod's scheme with no delay chip. Jason chose 5 Gb/s.

**DCU1** (the 45F's second DCU):
- one channel's TX and RX to a pair of U.FL connectors: a third output or a test port (built as MMCXs, J1003/J1004
  on TX2: no U.FL on the board, Prompt 45; its RX takes the fifth sampler, section 9);
- the other channel unused;
- **power and terminate unused channels as TN-02206 says.**

**Rails (DS FPGA-DS-02012):** VCC 1.2 V core (±5 %), VCCA 1.2 V (±3 %, low noise, its own LDO), VCCHTX 1.2 V, VCCHRX
(AC-coupled), VCCAUX 2.5 V, VCCAUXA 2.5 V, and VCCIO per bank.
- **Sequencing:** VCCA before VCCAUXA.
- **Budget the 5 Gb/s SerDes current** from the data sheet's tables.

**Clocks into the fabric:**
- a 25 MHz oscillator for LiteX's system PLL and Ethernet (or the PHY's 125 MHz);
- the LMK1D1204's OUT1, at the refclk frequency, to a PCLK pin, for the TX/RX datapath (the pod's P2C_CLK).

**Configuration:**
- Master SPI from the W25Q128JV (16 MB);
- JTAG and a UART through the FT2232H on USB-C, with rev A's faults fixed;
- PROGRAMN and DONE pins, and LEDs.
- **Recovery with nobody nearby** (strategy review B8, netlists rp13-rp15): a golden bitstream the flash falls back
  to, a MAX6369 watchdog (U1004) on PROGRAMN that the pMCU arms, and a boot strap (PMCU_BOOT0, PMCU_NRST) by which the
  FPGA can start the pMCU's ROM bootloader. docs/RECOVERY.md and docs/INTERFACES.md 7.

### 3.2 The rest of the digital side

- **Memory:** W9825G6KH SDRAM, 32 MB, 16-bit; the GNSS capture buffer and long patterns.
- **Ethernet:** RTL8211F-CG over RGMII, and an RJ45 with magnetics.
- **The pMCU:** STM32G071CBU6 on the FPGA's I2C (it was SYZYGY I2C). It keeps every job it had on the pod.
- **PPS:**
  - the GPSDO's 1PPS (SMA) to an FPGA pin, buffered as on the pod;
  - the ZED-F9P's TIMEPULSE (the JST) to an FPGA pin.

### 3.3 The pod's circuits, at 5 Gb/s

**Clock section:** REF IN (125 MHz in flight from the drone's LBE-1421, 10 MHz a lab option; the owner, 2026-12-01) ->
LMX2572 at **5.000 GHz** -> ADCLK944 (to 6.2 GHz) -> the flip-flops and the GNSS samplers; LMX2572 RFoutB ->
LMK1D1204 (refclk and the fabric clock). The LTC6957-1 squarer was in the path until netlist rp17 (2026-12-01): it
is DNP, and R180 / R181 carry REF IN round it (docs/review/DECISIONS.md of DroneChirp-TXR, "No squarer").

**Flip-flops:** NB7V52M (guaranteed to 10 Gb/s).

**Rows A-D:** A-1, B-1, C-7, D-7 (D-6 until 2026-11-25: its LC GNSS arms detuned as laid on the pod). Their images move up with the rate: row C's from 1875 to 3125 MHz
(docs/research/LINE_RATE.md of DroneChirp-TXR).

**The stub section (LS1-LS5 and its four printed stubs):**
- It was designed around the 3.75 GHz clock and the 3.75 Gb/s image region. **Retune it for 5 Gb/s.**
- Use DroneChirp-TXR/sim/filters_bank.py's stub model.
- The coordinator does this and hands the values over.

**Unchanged:** level monitor (ADL5904), step attenuator (PE43711), 10 dB pad, ESD, edge SMAs, the heater zone (TMP117s;
its set point per campaign since 2026-12-01: flight air + 55 C, 25-70 C, 65 C by default, docs/CAMPAIGN.md), and the GNSS front end (LNAs, samplers U710/U810, splitters, shield cans).

**Thermal:**
- The ECP5 dissipates about 1-2 W (estimate it from the data sheet's SerDes tables and Lattice's power calculator
  figures) and the PHY about 0.5 W.
- **Keep both out of the heater zone,** and redo sim/thermal_layout.py for the new outline. The zone's 35 critical
  parts must stay within the pod's ±1.5 C, lab to flight. (Since 2026-11-26 the gate is timing, not degrees: P2f at
  most 4.6 ps lab to flight, worst over the cover's variants, plus the level paths; docs/THERMAL.md 8, 12.)

### 3.4 Power from the drone

- **Input:** 7-26 V (2S-6S LiPo or the drone's 12 V), with reverse-polarity and inrush protection, on a locking
  connector (e.g. XT30 or Molex Micro-Fit). USB-C 5 V also powers the board on the bench, but not the heaters at full
  power: ideal-diode OR.
- **Buck to 5 V:** the pod's +5V (RF regulators) and the digital side; the heaters have their own buck (phase 2: up to
  9 W, four groups of 2.5 W at most; 3.0 W with the opt-in 1.2 ohm strings, DRONECHIRP_HEATER=1r2, docs/LAYOUT.md "Thermal").
- **3.3 V buck,** then the FPGA rails as in §3.1.
- **Monitoring:** every rail's current and voltage, as the pod's INA3221s do. The pMCU reports them.

### 3.5 Board

- **Stack:** JLC06161H-7628, 6 layers, 1.6 mm. Its top dielectric is 0.2104 mm, the same as the pod's JLC04161H-7628,
  so the pod's CPWG and RF line geometry carry over unchanged. **Since 2026-11-27: 8 layers, JLC08161H-7628**
  (1.6028 mm, the same 0.2104 mm of 7628 under F and over B; confirmed from JLCPCB's stack-up dialog 2026-12-01),
  FR4 TG170, vias in pads epoxy filled and capped (docs/STACK_8LAYER_PLAN.md; DECISIONS B10, Prompt 62).
- **BGA:** 0.8 mm caBGA381; JLCPCB rules as on ECP5-2ADC-2DAC.
- **Parts:** JLCPCB-assembled, both sides as needed. Consigned: the ECP5, and the pod's five lines (PE42540, ADL5904,
  NB7V52M, B8666, LFCV-1450+). No hand soldering except the GNSS shield cans, which clip on.
- **Outline and mounting:** as small as the parts allow. Four M3 holes; a thermal cover (mech/). Report the mass.
  (As built: 80 x 236 mm, six M3 holes with brass standoffs, mech/README.md.)

## 4. Gateware (LiteX, open toolchain: Yosys, nextpnr-ecp5, ecppack)

- **SoC:** VexRiscv (minimal or lite), about 62.5 MHz, from the 25 MHz clock; LiteEth (UDP and Etherbone); LiteDRAM
  (SDRAM); LiteSPI (flash: firmware and patterns); an I2C master to the pMCU; GPIO for TX_EN, RX_SEL, GNSS_EN and
  ALERT_N, as the pod's S lines.
- **SerDes:** liteiclink's ECP5 SerDes in raw mode, no 8b/10b, at 5 Gb/s.
  - The fabric side is 20 bits at 250 MHz (2:1 gearing). Keep the 250 MHz logic minimal: a gearbox to 40 bits at
    125 MHz.
  - **TX:** a pattern player from block RAM, any length up to about 400 kbit a lane. CHORD's 5 Gb/s pattern is 25,600
    bits; the patterns' first bit goes first on the wire.
  - **Gating:** TX_EN through both the fabric and the flip-flops, as the pod's INTERFACES.md §3.4 says.
- **RX:** the two GNSS samplers' 1-bit streams at 5 GS/s.
  - Raw capture into SDRAM, in bursts.
  - The GNSS DDC of DroneChirp-TXR/docs/gnss_timing/GATEWARE.md, re-derived for 5 GS/s.
  - Each sample counter labelled by the PPS and the F9P TIMEPULSE.
- **Registers:** the pod's register map (DroneChirp-TXR/docs/INTERFACES.md §4) where it applies, over Etherbone.
- **Host tool:** the Brain-1's dctx.py commands over UDP.
- **Prove:** in simulation (iverilog or Verilator), and with nextpnr timing met on the 45F-8BG381C at -8.
- **Risks, stated:**
  - the open flow's DCU at 5 Gb/s is unreported;
  - the RX CDR's jitter tolerance is specified only to 3.125 Gb/s.
  - **Plan a fallback to 3.75 Gb/s:** refclk 187.5 MHz x 20; LMX2572 at 3.75 GHz; the stubs as on the pod.

## 5. Firmware

- **VexRiscv (C, on LiteX's BIOS libraries):**
  - network setup (static IP, or DHCP if small);
  - the command server;
  - pattern loading from flash or UDP;
  - pMCU pass-through;
  - GNSS capture control;
  - status.
- **pMCU (STM32):** DroneChirp-TXR/firmware with:
  - the LMX2572 tables for 5 GHz;
  - the I2C host now being the FPGA;
  - the DNA and SYZYGY rules dropped;
  - every host check still passing.

## 6. Order of work

1. **The coordinator:** this plan; the 5 Gb/s RF changes (stubs, the LMX2572 and LMK plan); the rows' patterns at 5 Gb/s
   (done for C-7 and D-7 in sim/patterns_edge); CHORD's 5 Gb/s pattern on D-7.
2. **Board agent:** fork, schematic, ERC, pin plan, then placement, routing, DRC, thermal and release.
3. **Gateware agent:** in parallel from a provisional pin plan, then the board's real LPF.
4. **pMCU firmware changes.**
5. **The comparison with DroneChirp-TXR.**

## 7. Deviations and decisions in the schematic (board agent, phase 1, 2026-11-25)

Each is a change to sections 3-4 above, or a choice they left open, with its reason. Jason's open questions are listed
separately in CLAUDE_CODE_CHAT.md (the board agent's report).

**Clocks (3.1):**
- **LMK1D1204 OUT3 drives DCU1's REFCLK** (Y19/W20, AC-coupled) instead of a 100 ohm termination. The ECP5's REFCLK
  input terminates it (100 ohm on chip). DCU1 can then run from its own reference: liteiclink feeds each DCUA from its
  own EXTREFB, and the open flow's support for sharing DCU0's reference with DCU1 is not established. On a -25F the
  balls are unconnected and OUT3 is simply unterminated.
- **OUT2's test point is a U.FL through a DNP 100 nF**, not a DNP 0 ohm: a scope's 50 ohm to ground would load the
  LVDS driver's 1.2 V common mode (24 mA). OUT2 keeps its 100 ohm termination. (Since: MMCX J106, REFCLK TP, through
  470 ohm and a fitted 100 nF; docs/INTERFACES.md 2.)
- **The MC100EP196B's word comes from a TCA6416A beside it** (U107, 0x20 on the FPGA-pMCU bus; phase 2, 2026-11-25:
  14 lines off the cold slot's bridges, the coordinator). D0-D9 take LVCMOS with VCF and VEF open (VIH 2.0 V, VIL
  0.8 V, Table 9) straight from the expander's ports, which run on the chip's own +3V3_DLY (VCCP; the I2C side's VCCI
  on +3V3). LEN, SETMIN and SETMAX are ECL inputs (its Table 1): each reaches its expander port through 1 k with
  2.2 k down: 0 / 2.27 V for 0 / 3.3 V, inside VIH 2.075-2.42 V; 0 V is the LOW its internal 75 k pull-down gives an
  open pin (Table 4 note 3). At power-up the ports are inputs, so every D pin, LEN, SETMIN and SETMAX read LOW: the
  delay comes up transparent at D = 0 (the minimum) until the gateware writes it over I2C. EN and D10 are tied low,
  CASCADE open.
- **FTUNE is held at mid-supply by 10 k / 10 k** (the data sheet gives no internal default), with a DNP 4.7 k from a
  spare expander port (`DLY_FTUNE`, P15) for a two-level trim of its 60 ps.
- **The MC100EP196B has its own TPS7A9401 (+3V3_DLY, from +5V)**: its IEE is 140-175 mA (Table 9), with about 26 mA
  more in its output pull-downs; kept off the pod's +3V3_RF. Its input is AC-coupled and terminated 2 x 49.9 ohm to
  its VBB (10 nF to VCC, as its data sheet asks); its output has 150 ohm pull-downs and is AC-coupled into the
  LMK1D1204's IN0, whose pod termination is unchanged.
- **The 3.75 Gb/s fallback (4):** "187.5 MHz x 20" is not reachable: 3750 / 187.5 = 20 is not a CHDIV ratio. With the
  delay chip doing the alignment, CHDIV 16 serves both rates: 3.75 GHz / 16 = 234.375 MHz, DCU x16. No board change.

**The RX muxes (3.1, 3.3):** 100 nF a leg between each HD3SS3212's common port and the FPGA, and **1 k a leg to ground
on the mux's side**: with every port AC-coupled the switch needs its own bias (its data sheet, Figure 6 and Table 2:
"RBIAS ... 1 kOhm", "VBIAS can be GND"); 0.4 dB of the signal.

**The pMCU (3.2, 5):**
- Its I2C pull-ups (4.7 k) are on the board now (the Brain-1 had them).
- **PA0 and PA1 (R_GA and VIO_MON on the pod) read the USB-C's CC1 and CC2** through 10 k (`MON_CC1`, `MON_CC2`), so
  the firmware knows the USB source's current limit and can cap the heaters on the bench. With R_GA gone the pMCU
  needs a fixed I2C address (docs/INTERFACES.md 3).
- **Its NRST is also an FPGA ball** (open drain, `PMCU_NRST`): the FPGA can reset it.

**The FPGA (3.1):**
- **P2C_CLK's termination moved to the FPGA end**: 2 x 49.9 ohm across the pair, the centre at 1.1 V (20 k / 10 k
  from +3V3); it sat at the SYZYGY connector on the pod.
- **Every bank's VCCIO is +3V3**; the LVDS inputs work at any VCCIO on the left and right banks.
- **The PHY and SDRAM are the industrial grades** (RTL8211FI-CG, W9825G6KH-6I; -40 to +85 C) for a drone; the
  commercial ones are rated 0-70 C. The FPGA in section 1 is the C grade: see the open questions.

**Sheets:** the signal sheet grew to A0 (the delay chip and its regulator); the control sheet lost the SYZYGY connector,
its translators and the pod's input power; four sheets were added (FPGA, power, Ethernet, USB). Four M3 holes (six
since).

**Power (3.4):**
- **The input** (an XT30 since the same afternoon: section 9's additions): Molex Micro-Fit 3.0, 2 pins, SMT (43650-0212: latching, and JLCPCB places it); the drone's XT30
  needs a short adapter lead. An 8 A fuse (Littelfuse 0437008.WR), a **bidirectional** SMBJ28CA (a unidirectional TVS ahead of the
  reverse-polarity FET would carry a reversed battery: the LM7480 data sheet), then an **LM74800 with two AO4262E**:
  reverse polarity to -65 V, the inrush limited by HGATE's dV/dt (about 0.4 A for 5 ms), off above 28.3 V, on above
  6.0 V.
- **The 5 V buck is an LM61460** (an LM76005 since the same afternoon, section 9's additions; 6 A, 400 kHz; 36 V operating, kept below 29.1 V by the LM74800), and so is the
  **3.3 V buck** (1 MHz, from +5V): one BOM line, internally compensated, values from its data sheet's Table 9-2.
- **The mux is a TPS2121** (4.5 A): the drone's 5 V has priority; USB-C VBUS is cut off above 6.0 V; its status
  (`PWR_ST`) goes to an FPGA ball.
- **The core's 1.2 V comes from +3V3** (TLV62569), not +5V, so VCCIO8 always leads VCC (DS 3.5). **VCCA has its own
  TPS7A9401** with its sense after the shunt and no bead (a bead's drop would eat the +-3 %); VCCHTX and VCCHRX hang
  from it through 120 ohm beads. **+2V5 (VCCAUX, VCCAUXA) is a TPS7A9401 enabled by VCCA's power good**: VCCA before
  VCCAUXA. Six TPS7A9401s on the board, one line.
- **Monitors:** an INA226 for the drone input (0-36 V; the INA3221 stops at 26 V), two more INA3221s (0x42, 0x43);
  the pod's U411 now reads the board's whole +5V and +3V3. docs/INTERFACES.md 4 has the map.
- **USB-C alone needs a 3 A source**: without the heaters the board takes up to 2.73 A (docs/POWER_BUDGET.md).

## 8. Line rate: 5 Gb/s kept, after the trade-off Jason asked for (Prompt 40, 2026-11-25)

Jason: "4.6 Gb/s on the ECP5 would probably have been fine if it's better in other dimensions (stability, phase locking
to the GPSDO, reliability)... you should decide how much added cost and complexity 5 GHz would be."

- **x16 is unavoidable at any rate.** The LMX2572 alone can feed the ECP5's DCU only a x16 refclk:
  - its CHDIV has no 20 or 25;
  - SYSREF makes fVCO / (4 x PRE x DIV), with DIV even and at least 4.
  - So the open flow's unproven x16 (Jason's list, E1) is the same at 3.75, 4.6 and 5 Gb/s.
- **4.6 Gb/s via SYSREF** (the pod's delay scheme, with no delay chip) needs PRE = 1 and DIV = 4.
  - Table 141 lists "1 (Bypassed)", but R71's field description says only 2 and 4 are valid, and the Post-SR input
    would sit at its 2300 MHz limit.
  - That trades a proven $14 part for a contradiction in the data sheet.
- **What 5 Gb/s costs over that:** the MC100EP196B, its LDO and about ten passives (about $16), 14 FPGA pins (plenty
  spare) and about 1 cm2.
- **What it buys:**
  - eye centring in the FPGA's own hands;
  - row C's images at 3.1 GHz, not 2.7;
  - +0.4 dB a line for CHORD (sim/patterns_instrument).
- **The same hardware runs 4.5-5.0 Gb/s from firmware alone.** The stub section (sim/stubs_5g.py), checked at 4.5 and
  4.6 GHz, gives the clock line -36/-43 dB and fb + f -50/-58 dB. Below about 4.5 GHz the stubs would need retuning.
- **Phase locking to the GPSDO is the same either way:** an integer-N LMX2572 from the GPSDO's 125 MHz (the flight
  reference since 2026-12-01: fPD 62.5 MHz, N 40 at 5 GHz (2026-12-24; 31.25 and 80 before); 4.6 GHz is integer only at fPD 25 MHz, R 5, N 92), or from a
  lab 10 MHz (fPD 10 MHz, N 250 at 5 GHz; 230 at 4.6).
- **Decision (coordinator): keep 5.0 Gb/s.** Fall back to 4.5-4.6 Gb/s in firmware if 5 Gb/s misbehaves on the bench.

## 9. Telemetry, test access and the in-flight monitor (Prompt 40)

docs/TELEMETRY.md. Both boards get:
- the reference counted in the FPGA;
- Vtune and two more detectors on a slow I2C ADC;
- more temperatures, an environment sensor and an IMU;
- a trigger output;
- MMCX test points through resistive pick-offs.

**The ECP5 board also gets a fifth NB7V52M** sampling either channel's filtered output into DCU1 ch0 RX, for in-flight,
line-by-line measurement of the transmitted signal.


**Decisions and additions after phase 1 (coordinator, Jason; 2026-11-25 afternoon):**
- **Input XT30** (XT30PW-M30.G.Y, right-angle, through-hole: JLCPCB's THT assembly; pad 2 +). **Oscillator** HCI
  CO32H4-25.000-33JDTSN. **The 5 V buck is an LM76005** (60 V): 398 kHz, IHLP-4040 6.8 uH (13.5 A saturation), 220 uF
  polymer + 2 x 47 uF, 22 nF soft start, forced PWM, PGOOD to an FPGA ball (BUCK5_PG). The LM61460 stays for 3.3 V.
- **The heaters have their own mux:** a second TPS2121 (drone first, USB second) feeds +5V_HEAT, measured by an INA226
  at 0x46; the main mux's worst case falls from 3.99 A to 2.55 A of its 4.5 A. USB's whole current still passes VBUS's
  shunt (0x42 channel 1).
- **Telemetry (docs/TELEMETRY.md items 1-10)** on a new sheet (gen/sch_telem.py): REF_MON (LTC6957-1 OUT2 to H2/G1;
  since netlist rp17 REF IN's bypass node through R182, to L20/M20: docs/INTERFACES.md 2),
  Vtune's follower, an ADS7128 at 0x17 (the TLA2528 had 28 in stock, the ADS7828 none), ADL5904s on the reference and
  the 5 GHz clock, seven TMP1075s (0x58-0x5E), a BME688 (0x76; the BME280 had 3), an LSM6DSO (0x6A), TRIG OUT (both
  halves of a 74LVC2G17 through 68 ohm each: one gate through 33 ohm would need 40 mA into 50 ohm), ten MMCX test points
  (the pod's BWMMCX-KE; no U.FL: Prompt 45), and **the fifth sampler** into DCU1 ch0 RX through an absorptive PE42540
  from either channel's post-filter line (470 ohm taps, the same shunt on both lines whichever is picked; was a PE4259 and
  a 220 ohm tap).
- **A second ADCLK944 stage** clocks all three samplers (the item's "cascade" option: no stocked 1:6-1:8 fan-out to
  5.5 GHz); the first stage keeps the flip-flops and gives its spare output to the 5 GHz detector and the CLK TP.
- **+2V5_SMP**, a seventh TPS7A9401, powers the second stage and the three samplers: +2V5_CML would have carried
  0.97 A of its 1 A. The PE4259 runs on +2V5_SMP (its VDD maximum is 3.3 V; +3V3_RF reaches 3.37 V) with MON_SEL
  level-shifted by a 74LVC1G17. (The absorptive PE42540 that replaced it, U1402, runs on +3V3.)
- **Row D is D-7** (hp200, LFCV-1450+, LFCV-1450+, LFCG-1800+; the pod's build/filter_rows_revb.json): the LC GNSS arms
  detuned as laid on the pod.

## 10. No companion computer (Prompts 41-42, 2026-11-25)

- **The setting:** the drone carries a Cube Orange flight controller and this board; nothing else computes, and no
  high-rate link reaches the ground. §1's "GNSS sample streaming to the drone's companion computer" is withdrawn.
- **Instead,** docs/TELEMETRY.md items 11-13:
  - **11:** the GNSS baseband (L1/E1 + B1I, both antennas, 2-bit I/Q, 12.5 MB/s) is recorded to on-board storage, a
    microSD or eMMC.
  - **12:** the ZED-F9P's raw measurements are logged with it.
  - **13:** the board talks MAVLink to the Cube Orange (logging the autopilot's state, taking commands, reporting status).
- **Post-processing:** GNSS-SDR and RTKLIB, against the ground station's data.
- **Storage and the F9P link, as built (board agent, 2026-11-25; docs/research/STORAGE_AND_F9P_LINK.md):** both media on
  bank 7: a microSD in a hinged-lid Hirose DM3CS-SF and a soldered 128 GB eMMC (Foresee FEMDRW128G-88A19 from JLCPCB's shelf since netlist rp16, the Kingston EMMC128-IY29-5B111 consigned before;
  via-in-pad for its 0.5 mm balls); one LiteSDCard core, muxed. Each ZED-F9P on its own I2C bus through a TCA4307 (J901,
  J902, JST-GH 6), both TIMEPULSEs to GR_PCLK balls (PPS_F9P J3, PPS_F9P_B H4). The F9P UART is gone.

