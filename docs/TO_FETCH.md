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

1. **JLCPCB's 8-layer 1.6 mm impedance stack-up table** (the JLC08161H-* names and every layer's copper and dielectric
   thickness, with a 7628 0.2104 mm L1-L2 prepreg if one exists) -> `docs/research/JLC_8LAYER_STACK.md` (or a screenshot
   in `datasheets/jlcpcb/`).
   - **Where:** JLCPCB's order page with 8 layers and impedance control selected shows the stack-up choices, or ask
     JLCPCB support. The public pages (jlcpcb.com/impedance, the calculator guide, the capabilities page) list only the
     4- and 6-layer stacks (fetched 2026-11-26); /help/article/jlcpcb-multilayer-stackup is 404.
   - **Unblocks:** the 8-layer first-pass trial's stack (pre-approved as a trial only) uses an assumed stack (F 35 um,
     7628 0.2104 mm, In1 ground, then cores and prepregs as the 6-layer's) until then; adopting 8 layers needs this
     table to check the RF lines (F over In1) are unchanged. Not blocking the trial.
