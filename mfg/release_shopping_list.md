# Shopping list for two assembled boards (rev A)

JLCPCB's stock was read on 2026-12-25 at 13:58, as the **free** count: the smaller of its `stockCount` and `canPresaleNumber`, which is what others' orders leave.
Digi-Key's prices are from its search pages of 2026-11-23 to 2026-12-25. **Nothing has been bought.** `mfg/stock_check.py` asks JLCPCB again at every release.

**The pod comes first.** It takes the same flip-flop, switch and filters. The table in section 2 says where one shelf does not hold enough for both.

## 1. First, weeks before the board order: buy elsewhere, send to JLCPCB

| Part (maker's number) | Where on the board | Digi-Key number | Needed | **Buy** | Price each | Sum |
|---|---|---|---:|---:|---:|---:|
| LFE5UM5G-45F-8BG381I, Lattice, the FPGA, industrial grade | U1001 | 220-2108-ND (Mouser 842-5UM5G45F8BG381I, $85.60 seen) | 2 | **2** | $101.75 | $203.50 |
| ADL5904ACPZN-R7, Analog Devices, level detector | U203, U303, U1404, U1405 | 505-ADL5904ACPZN-R7CT-ND | 8 | **10** | $6.58 from 10 | $65.80 |
| LFCV-1450+, Mini-Circuits, filter | FL2401, FL2402, FL3401, FL3402 | 3157-LFCV-1450+CT-ND | 8 | **9** | $7.81 | $70.29 |
| B39162B8666L210, Qualcomm RF360, filter | FL2301-FL2303, FL3301-FL3303 | B39162B8666L210CT-ND | 12 | **13** | $1.742 from 10 | $22.65 |
| S0911-46R, Harwin, shield clip | SH711-SH716, SH721-SH726, SH811-SH816, SH821-SH826 | 952-4312-1-ND | 48 | **49** | $0.402 from 25 | $19.70 |
| USB4105-GF-A-120, GCT, USB-C jack | J1201 | product 14559037, cut tape | 2 | **3** | $0.80 | $2.40 |

**Together about $384** without shipping. Order cut tape, not loose parts.

- **The FPGA's spare.** JLCPCB asks for "an additional quantity" on consigned lines. A third FPGA costs $102: ask JLCPCB first. The FPGA has no JLCPCB code; the line is
  opened with the maker's number.
- **The industrial grade is on purpose.** JLCPCB lists only the commercial 8BG381C (C7215983, none in stock). The chip runs hot in still air (docs/THERMAL.md).
- **Take the USB jack's -120, not the -060.** The -060 (C3025063) is in stock but has 0.6 mm stakes, too short for this 1.6 mm board.
- The four lines in the middle are the pod's as well: one parcel can hold both boards' parts, under one JLCPCB code each.

## 2. The same day: buy into JLCPCB's own parts library

| JLCPCB code | Part | Where | **Buy** | Free | The pod needs |
|---|---|---|---:|---:|---:|
| C603398 | NB7V52MMNHTBG, flip-flop | U201, U301, U710, U810, U1403 | **10** | **16** | 8: **not enough for both** |
| C897392 | MC100EP196, delay chip | U105 | **2** | **9** | none |
| C17553633 | PE42540G-Z, switch | U206, U207, U306, U307, U1402 | **10** | 26 | 8 |
| C29788849 | LFCG-360+, filter | FL2101, FL3101 | **4** | 28 | 4 |
| C4989717 | LFCG-1800+, filter | FL2304, FL2403, FL3304, FL3403 | **8** | 47 | 8 |
| C719928 | FEMDRW128G-88A19, eMMC, **$126 each** | U1505 | **2** | 47 | none |
| C49851 | INA226AIDGSR, current sensor | U1302, U1312, U1420 | **6** | 120 | |

If the pod has taken its eight flip-flops, buy ten NB7V52MMNTXG at Digi-Key (488-NB7V52MMNTXGCT-ND, $16.84 seen) and send them with section 1.

The eMMC is the second storage beside the microSD card. Left off the order it saves $126 a board and changes no copper. **Do not buy it yet:** the owner decides after a write test of a
128 GB card (2026-12-25). The recorder needs 6.25 MB/s, and its 8 MB buffer bridges a pause of 1.3 s (gateware/RECORDER_PLAN.md). If the eMMC is dropped, the release is made again.

All 191 other lines have more than 25 times the need free.

## 3. With the board order, or any time: for our own bench

| Part | Where | Digi-Key number | Needed | **Buy** |
|---|---|---|---:|---:|
| S03-15100300R, Harwin, shield can 15 x 10 mm | over the GNSS front ends, clipped on by hand | 952-S03-15100300RCT-ND | 8 | **10** |
| XT30U-F with a lead, a fan for the FPGA, a TC2030-IDC-NL cable, MMCX plug to SMA leads | bench | | | |

Whether the lab has them was not checked.
