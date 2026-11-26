# Firmware changes for rev B (firmware 0.2)

The hardware changes are in `docs/REVB.md`. The firmware follows `gen/bank.py`, `gen/sch_bands.py`,
`gen/sch_control.py`, `gen/sch_gnss.py` and `gen/sch_signal.py`. The register contract is `docs/INTERFACES.md`
section 3.

## Bands: rows A-D on PE42540s

- **Rows.** The band enum is now the filter rows:
  - `BAND_ROW_A` = 0, 10-350 MHz;
  - `BAND_ROW_B` = 1, 200-1100 MHz;
  - `BAND_ROW_C` = 2, 900-1875 MHz, GNSS L1 stopped;
  - `BAND_ROW_D` = 3, 200-1875 MHz, GNSS L1 stopped.

  It replaces `BAND_HIGH`, `BAND_LOW`, `BAND_LBAND` and `BAND_BROAD`. `BAND` stays at 0x5A and `BAND_DRIVEN` at
  0x5C, with the same layout: A in [1:0], B in [3:2]. `BAND_PAIR(a, b)` builds a value.
- **Codes.** Each row's code per channel is `gen/bank.py` `BAND_CODE`, the (V1, V2) at the incoming switch:

  | Row | Channel A | Channel B |
  |---|---|---|
  | A | L L | H L |
  | B | L H | H H |
  | C | H H | L H |
  | D | H L | L L |

  The outgoing switch takes V1 inverted (one 74LVC2G14 gate) and V2 itself, where rev A inverted both.
- **Power-on.** `BAND` now powers up as **0x000E**: A on row C, B on row D. That is where the pulls hold the lines
  (A's up, B's down), and both rows stop GNSS L1. Rev A powered up at 0x0000, both on the high band. `hw_init()` and
  `app_init()` drive the pulls' levels, so nothing moves at boot.
- **The change sequence**, from the PE42540 data sheet (Table 3):
  - V2 now follows V1 by `BAND_EDGE_GAP_US` = 40 us when both lines move. With VSS_EXT grounded (its internal
    negative generator) the switch toggles at 25 kHz at most.
  - `BAND_SETTLE_US` went from 40 to 100 us. The PE42540 settles to 0.05 dB in 18 us at most after a rising edge,
    45 us after a falling one; the ADRF5040 took 9 us.
  - A channel is now muted for 100-140 us per change.
- **The table and its check.** `tools/band_table.py` now checks `gen/bank.py` against:
  - the PE42540's pins (RF1 18, RF2 7, RF3 23, RF4 2) and its truth table (Table 5);
  - the V1-only inversion;
  - `BAND_CODE`;
  - the pulls' rows.

  It regenerated `test/gen/band_table.h`, which adds `bank_out_inverted`.
- **The simulator** (`test/sim.c`) models the PE42540: it decodes the second switch from V1 inverted and V2, uses
  45 us as the settle limit, and counts edges closer than 40 us (`sim_band_fast_edges`).
- **The tests.** `test/test_band.c` is rewritten for the rows, the new pulls, the gap and the 25 kHz count.
  Comments in `src/app.c`, `src/config.h`, `src/regs.h`, `src/regs.c`, `src/board.h` and `src/target/hw_stm32.c`
  no longer name the high/low/L/broadband bands or the ADRF5040.

## Negative supply removed

- **No -3V3 monitoring.** The LM2776 and the -3V3 rail are gone. `NEG3V3_MIN_MV`/`NEG3V3_MAX_MV`,
  `monitor_neg_valid()`/`monitor_neg_mv()` and the -3V3 check in `monitor_cycle()` are removed.
- **STATUS[13] is reserved.** `ST_NEG_BAD`'s logic is removed. STATUS[13] and its alert-latch bit always read 0, so
  the map does not shift.

## +2V8_GNSS on U411 channel 3

- **The channel.** U411 channel 3 now reads the GNSS LNAs' rail through R901, a 50 mohm shunt (its shunt entry went
  from 0 to 50 mohm): bus voltage at IN- (8 mV LSB) and current (0.8 mA LSB).
- **The registers:**
  - **0x6A `GNSS_MV`**: signed mV, +2V8_GNSS. This was `NEG3V3_MV`; the address is reused.
  - **0x76 `GNSS_MA`**: signed mA, its current. The slot was free.

  Both read 8000h while U411 is missing or failed, and 0 before the first telemetry cycle.
- **The sanity flag, STATUS[15] `ST_GNSS_BAD`.** STATUS[15] was free. The flag is set when the rail carries more
  than 5 mA (`GNSS_ON_MA`) and reads outside 2.7-2.9 V (`GNSS_RAIL_MIN_MV`/`MAX_MV`).
  - It must hold two cycles in a row either way (`MON_BAD_CYCLES`), so a switch-on caught inside one 106 ms
    average is not flagged.
  - 0 V at 0 mA is "off" (S3 low), not a fault.
  - It is always in the alert latch (`AL_ALWAYS`).
  - A dead LDO with S3 high also reads 0 V at 0 mA. Only the gateware, which drives S3, can tell the two apart.
- **The simulator** models U411 channel 3 as `env.gnss_mv` / `env.i_gnss_ma` (off at reset).
- **The tests.** `test/test_monitor.c` replaces the -3V3 tests: the readings off and on, the flag at 2.60 and
  3.00 V, the boundaries, no fault at 0 mA or at 4 mA, a fault at 8 mA, one bad cycle tolerated, and nothing with
  U411 missing.

## Detectors: ADL5904

- **The defaults.** `DET_SLOPE_UV_PER_DB` is now 36500 and `DET_INTERCEPT_CDBM` is -3520: the ADL5904's 36.5 mV/dB
  and -35.2 dBm (Table 1, 10 MHz, 25 C, -25 to -10 dBm). They were the LTC5582's 29.5 mV/dB and -86.3 dBm.
- **The conversion** is unchanged in form: P = VRMS / slope + intercept at the detector's input, through CAL.
- **Comments** (`config.h`, `telemetry.c`, `regs.h`) give:
  - the range, -30 to +15 dBm (0.19-1.83 V);
  - the tap, 220 ohm into 49.9 ohm || ADL5904: 14.6 dB of coupling (`sim/consigned_parts/README.md`), about
    -18 dBm at the detector for the nominal output;
  - the spread of slope and intercept over 10-1900 MHz: within about 0.3 dB of the 10 MHz pair at -18 dBm.
- **The simulator** now defaults to 628 mV, which is -18 dBm. `test/test_regs.c` checks -18.00, -29.99 and
  +14.94 dBm and a CAL intercept.
- **CAL.** A board whose flash CAL block was saved by firmware 0.1 keeps the LTC5582 numbers. Write new ones (or
  erase the block) after updating.

## Squarer: LTC6957-1, and the PLL's OSCin

- **FILTA/FILTB** control is unchanged. Comments now name the LTC6957-1.
- **OSCin termination** (coordinator's request):
  - The LTC6957-1 drives OSCin as LVPECL, AC-coupled by 100 nF on each leg, with 150 ohm pull-downs at the squarer
    (R106, R107) and an external 100 ohm across OSCinP/OSCinM. That resistor is **R108** in
    `hardware/checks/netlist.net`, not R106.
  - `tools/lmx2572_regs.py` set IPBUF_TYPE = 0 (differential: right) and **IPBUF_TERM = 1** (internal 50 ohm on each
    pin: wrong, a double termination with R108). It now sets **IPBUF_TERM = 0**.
  - R5 is now 0x20C8 in all four plans; it was 0x28C8. `src/gen/lmx2572_regs.h` and the test vectors are
    regenerated.
  - `test/test_lmx2572_words.py` checks the new value, and IPBUF_TERM leaves the "not from the data sheet" list.
  - Rev A's LTC6957-2 (LVDS) had the same 100 ohm, so rev A's table was wrong in the same way.

## Flip-flops, GNSS samplers, RX muxes

- **Flip-flops.** No firmware change.
- **The GNSS samplers, RX muxes and LNAs** follow the Brain-1's gateware: S2 (`S_RX_SEL`) and S3 (`S_GNSS_EN`).
  Neither reaches a pMCU pin, and the pMCU has none free. This is documented in `docs/INTERFACES.md` section 3 (its
  new opening paragraph), `src/app.c` and `README.md`.

## Identity

- **Firmware version** 0.1 to **0.2** (`FW_VERSION_MINOR`): the VERSION register and DNA firmware registers
  0x0000-0x0001.
- **The DNA's `product_version`** "A" to **"B"** (`tools/pod_dna.json`, regenerated `src/gen/dna_image.h`;
  `test/run_smartvio.py` checks "B").
- **The DNA's 3.3 V maximum** went from 400 to **750 mA** (`tools/pod_dna.json` `max_3v3_load`, regenerated
  `src/gen/dna_image.h`; `test/test_dna.c` checks 750). This is the coordinator's rev B estimate of 0.62-0.65 A,
  with headroom:
  - rev A's about 0.35 A;
  - about 0.22 A more on +2V5_CML for two more NB7V52Ms and two more ADCLK944 outputs. U406 is a linear regulator
    from +3V3, so all of it comes from 3.3 V;
  - the LNAs' 40 mA, the two HD3SS3212s (about 1 mA) and the LP5907's quiescent current.

  `sim/budget.py` was not touched and still describes rev A.
- **What the carrier allows:**
  - SYZYGY spec Table 9 and 4.2: at most 2 A per rail per pod. The DNA fields are uint16 mA at header offsets 8
    (5 V), 10 (3.3 V) and 12 (VIO), per DNA spec Table 4.
  - The Brain-1's Port B, per `docs/research/SYZYGY_TXR_FACTS.md`: 3.3 V "2 A" (whether per port or shared is
    unconfirmed), 5 V "2.5 A (Shared with USB +5V Output)", VIO group 2 (ports B, C, D) 4 A.
  - 750 mA is inside all of these.
  - The Brain-1's `smartvio-brain.cpp` defines the load offsets but does not check them. They are declarations for
    the user, not a gate.
- **The other DNA loads are unchanged:** `max_5v_load` 1600 mA (the heaters at their 6.5 W cap plus the RF
  regulators; the thermal rerun may move the cap) and `max_vio_load` 10 mA.

## Docs

- **`docs/INTERFACES.md` section 3:**
  - what the pMCU controls (and that the GNSS receiver is the gateware's);
  - 3.1 the band sequence;
  - 3.2 `DET_A/B`;
  - 3.3 the band pins, the detector pins and REF_FILTA;
  - 3.6 `BAND`'s power-on, `GNSS_MV`, `GNSS_MA`, U411 channel 3, the limits, the row table, the STATUS bits and the
    detectors;
  - 3.7 the row-A pattern.
- **`firmware/README.md`** to match.
- **Left for their owners** (sections 1 and 2 of `docs/INTERFACES.md` are not the firmware's):
  - section 1's S1 row still lists "-3V3 out of range" among ALERT_N's causes;
  - section 2 still names "LTC6957-2, LVDS";
  - the header still says "Rev A, 2026-11-22".

## Checked

- `make`: builds with `-Wall -Wextra -Wshadow -Werror`, no warnings. 24,680 B text (was 24,488).
- `make test` passes:
  - the band table;
  - 15,992 unit checks, 0 failures;
  - the LMX2572 words, 1,430 checks;
  - smartvio, 0 failures.
- **Planted faults**, run in a scratch copy, each failing the tests:
  - no V1-V2 gap;
  - a wrong code;
  - `app_init()` without the gap;
  - the GNSS flag ignoring its current;
  - the GNSS flag out of the alert latch;
  - U411 channel 3's shunt wrong;
  - the LTC5582's slope;
  - the old both-inverted decode in the simulator;
  - the old 0x0000 default.

  `tools/band_table.py` catches a wrong pull, CODE, outgoing throw, BAND_CODE or ORDER. A `BAND_SETTLE_US` under
  the data sheet's 45 us does not compile (`test_band.c`'s static asserts); 50 us passes, as it should, since the
  100 us is margin.
- **`make check-gen`** passes for the LMX2572 words, the DNA and the band table. `tools/heater_design.py --check`
  fails, as it did before this change: `build/thermal_layout_4g.json` no longer matches the model, because the rev B
  thermal layout has not been rerun (`docs/REVB.md`, open items). That is outside the firmware.

## Heaters (2026-11-24, from the rev B thermal layout)

- The heater budget is 7.2 W, up from 6.5 W:
  - `HEATER_MAX_MW_DEFAULT` and `HEATER_MAX_MW_LIMIT` are 7200 in src/config.h;
  - `P_TOTAL_MAX` is 7.2 in tools/heater_design.py.
- The layout is f953 (sim/THERMAL_LAYOUT.md "Rev B"). It needs 7.10 W in prop wash.
- tools/heater_design.py reads build/thermal_layout_revb.json. `C_TOTAL` is scaled to rev B's zone: 36.9 J/K.
- The set point stays at 65 C: at 70 C the PLL's spot would pass 85 C.
- The loop gains are regenerated (`make gen`).
- test_regs.c and test_heater.c now take the limits from config.h.
- 15,992 checks pass, and check-gen passes.
