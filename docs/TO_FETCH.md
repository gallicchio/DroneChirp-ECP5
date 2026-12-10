# To fetch: what only a person can get (CLAUDE_PCB.md section 41)

Outstanding items only. Jason's main list is ~/pcbs/DroneChirp-TXR/docs/TO_FETCH.md; it points here.
(The MC100EP196B data sheet came 2026-11-25: datasheets/onsemi/; LEN low is transparent, as assumed.)

Each item: what, where it goes, what it unblocks. Items that block work now are marked **BLOCKS**.

## Gateware agent (2026-11-25)

1. **A Lattice Diamond PCS configuration for this board's DCU at 5 Gb/s from 312.5 MHz x16** ->
   `gateware/docs/diamond_pcs_5g_x16/` (send the whole generated PCS folder).
   - **What to run:** Diamond (3.12 or later, with a licence covering the LFE5UM5G-45F). New project, device
     LFE5UM5G-45F-8BG381C. IP Catalog / Clarity Designer: Architecture Modules > PCS, "DCU0", 2 channels.
     - Instance tab: protocol **10BSER**; mode Rx and Tx; Tx Max Data Rate **5.0 Gb/s**; PLL multiplier **16X**;
       refclk **312.5 MHz**; Tx and Rx rate full; Tx and Rx FPGA bus width **16/20-bit**; CDR multiplier 16X.
     - SerDes tab: TX and RX termination 50 ohm, AC coupling, LEQ disabled, defaults for the rest.
     - PCS tab: 8b10b encoder and decoder **disabled**, word alignment **disabled**, link state machine
       **disabled**, CTC FIFO **disabled**, FPGA bridge FIFOs enabled (the defaults).
     - Control tab: defaults (reset sequence logic on).
     - Generate. Optionally also an EXTREF module (termination 100 ohm, DC bias enabled).
   - **What to send back:** the generated PCS module directory: its `.txt` (the attribute file that lists every
     `CHx_*` and `D_*` value), the `.v`, the `.lpc`. Nothing needs to be built.
   - **Why:** the open toolchain sets the DCU's undocumented TX PLL and CDR values (`D_CMUSET*`, `D_SETICONST_*`,
     `D_SETIRPOLY_*`, `D_REQ_ISET`, `D_PD_ISET`, `D_SETPLLRC`, `CHx_DCO*`, `CHx_AUTO_*`) as liteiclink does, from a
     10BSER sample of unrecorded rate. liteiclink's recorded 5 Gb/s run used them at 250 MHz x20; nobody has recorded
     x16 from 312.5 MHz. A diff against Diamond's values (gateware/tools/dcu_report.py prints ours: 104 parameters,
     gateware/docs/DCU_PARAMETERS.md) is the cheapest check before the board. **Unblocks:** confidence in the default
     5 Gb/s build; if they differ, the change is one table in gateware/dcu_raw.py.
   - **Needs:** a Diamond installation and licence (not on this PC).

## Layout agent 4 (2026-11-26)

1. **DONE 2026-12-01 (owner's screenshots, docs/images/jlc/; STACK_8LAYER_PLAN 1.1).** **JLCPCB's 8-layer 1.6 mm impedance stack-up table** (the JLC08161H-* names and every layer's copper and dielectric
   thickness, with a 7628 0.2104 mm L1-L2 prepreg if one exists) -> `docs/research/JLC_8LAYER_STACK.md` (or a screenshot
   in `datasheets/jlcpcb/`).
   - **Where:** JLCPCB's order page with 8 layers and impedance control selected shows the stack-up choices, or ask
     JLCPCB support. The public pages (jlcpcb.com/impedance, the calculator guide, the capabilities page) list only the
     4- and 6-layer stacks (fetched 2026-11-26); /help/article/jlcpcb-multilayer-stackup is 404.
   - **Unblocks:** the 8-layer first-pass trial's stack (pre-approved as a trial only) uses an assumed stack (F 35 um,
     7628 0.2104 mm, In1 ground, then cores and prepregs as the 6-layer's) until then; adopting 8 layers needs this
     table to check the RF lines (F over In1) are unchanged. Not blocking the trial.

## 8-layer scoping agent (2026-11-27)

1. **Stack-up dialog DONE 2026-12-01 (docs/images/jlc/); the price is still open, with mfg/price_check_8layer/.** **JLCPCB's cart for this board on 8 layers, and the Layer Stackup dialog of JLC08161H-7628** -> a screenshot in
   `datasheets/jlcpcb/` and the figures in docs/STACK_8LAYER_PLAN.md §1.1 and §3 item 14.
   - **What:** 8 layers, 1.6 mm, impedance control, JLC08161H-7628, 80 x 235.5 mm, ENIG, 5 pcs: the price, the build
     time, and the template's surcharge (its record's fee fields read 330 / 55 with no units). Then the same order with 6
     layers (JLC06161H-7628) for the delta.
   - **Tried:** jlcpcb.com/multi-layer-pcb (404); jlcpcb.com/impedance and /capabilities/pcb-capabilities have no
     8-layer price or lead time (fetched 2026-11-27). Layout agent 4's item 1 above (the table itself) is answered
     except for this dialog check: CostasLink-FMC docs/research/JLC_8LAYER_STACK.md, re-read today.
   - **Unblocks:** the cost line of the 8-layer decision (STACK_8LAYER_PLAN.md §6 step 1). Not blocking D.

## Layout agent 10's heater helper (2026-11-27)

1. **The power derating curves of two heater resistors** -> `datasheets/` (the PDFs as LCSC serves them).
   - **What:** FOJAN FRC2512F1R50TS (LCSC C2934054, the fitted 1.5 ohm heater element, 1 W, 20 on the board in
     netlist rp17; the opt-in 1.2 ohm strings' FRC2512F1R20TS, C2960682, is the same series) and Vishay
     CRCW12061R00FKEAHP (C844653, the 1 ohm heater sense, 0.75 W). For each, the temperature where derating starts and
     where it reaches zero. Assumed: 70 C and 155 C, the usual thick-film curve.
   - **Tried:** `tools/jlc_datasheet.py C2960682` (and C5123620) returned a 142-byte non-PDF from wmsc.lcsc.com. The
     LCSC datasheet page has only its title, and searches found no FOJAN FRC series PDF (all 2026-11-27).
   - **Unblocks:** the resistors' margin at the zone's 70-80 C, stated in docs/THERMAL.md 11 and gen/parts.py: at the
     default 0.50 A, 0.375 W in an element's 0.88 W and 0.25 W in the sense's 0.66 W at 80 C (the 1.2 ohm option at
     0.60 A: 0.43 W and 0.36 W). Not blocking.
2. **Withdrawn 2026-12-09: the BCP56-16's data sheet.** Neither board fits the BCP56 any more: the ECP5's Q501-Q504
   and the pod's RC3 are BUK98150-55A/CUF (docs/review/DECISIONS.md of DroneChirp-TXR, 2026-12-01), and the pod's
   RC2.1 will not be produced.

## Simulation agent S5 (2026-12-01): two vendor SPICE models for the heater loops

Both are withdrawn (2026-12-09): both boards now fit the BUK98150-55A/CUF, whose maker's model is held (below). Kept
as one line each so the pod's list, which had the same two items, can be matched.

1. **Withdrawn 2026-12-09: Infineon's BSP295 SPICE model.** The BUK98150-55A/CUF replaced the BSP295 on Q501-Q504
   (adopted 2026-12-01 after S6's SOA and phase-margin checks: docs/THERMAL.md 11.5; Nexperia's own model of it is
   held, sim/PATH_MODEL.md 11.17). infineon.com never served the model (HTTP 202, empty, 2026-12-01).
2. **Withdrawn 2026-12-09: Nexperia's BCP56 SPICE model** (the pod's RC2.1 pass device; RC3 fits the BUK98150-55A/CUF,
   and RC2.1 will not be produced).

Held (fetched with curl's own identity, 2026-12-01): TI's TLV9062 PSpice model rev E, the one model TI publishes for
the TLV906x family, ti.com/lit/zip/SBOMAG1, as `datasheets/spice/TLV9062_ti/tlv9062.lib` (not committed, like every
vendor file).

Schematic agent 2, item 6 (2026-12-01; the BUK98150-55A/CUF did replace the BSP295 the same day, so this stands; not blocking): the current revisions of **Nexperia's BUK98150-55A data sheet and SPICE model** and **Infineon's IRLL024N data sheet** from the makers' own pages -- nexperia.com answered curl with HTTP 403 and infineon.com with an empty HTTP 202, so `datasheets/BUK98150-55A_Nexperia_2014-03-19.pdf`, `datasheets/IRLL024NPbF_IR_PD-95221.pdf` and `build/sa2_item6/models/BUK98150*` are the Wayback Machine's copies of the makers' files (web.archive.org, fetched with curl's own identity).

## FG2 helper A (2026-12-01): the STM32 I2C bootloader protocol (not blocking)

**ST AN4221, "I2C protocol used in the STM32 bootloader"** (the current revision, PDF) -> `datasheets/an4221.pdf`,
with a text copy in `datasheets/txt/`. st.com's URL for it answered HTTP 404 to the fetch. `gateware/firmware/recover.c`
follows the frames as stm32flash's I2C port sends them (which cites AN4221: Get read as one N + 2 byte frame, a checksum
after the erase's page count) and AN2606 (in `datasheets/`). **Unblocks:** a check of the two details the PC model
cannot settle: how the G07x's bootloader answers a Get read of the wrong length, and the Write Memory alignment it
requires (recover.c writes whole double words at 8-byte addresses, which is safe either way). Before the first
pMCU reflash on a bench.
