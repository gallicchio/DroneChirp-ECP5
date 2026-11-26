# Vendor data kept out of the repository

The public repositories carry no third-party vendor data files (Jason, 2026-11-26), only our own models and results.
The simulations and 3D views that read these files need them fetched first, into the paths below. The vendor PDFs and
datasheets are already excluded (datasheets/; tools/jlc_datasheet.py and tools/adi_datasheet.py fetch them).

## Filter S-parameter files (sim/integrated_filters/<part>/)

Download each part's S-parameter files from its maker's product page into `sim/integrated_filters/<part>/`, keeping
the maker's file names. These are Mini-Circuits (CBP-, HFCG-, HFCN-, LFCG-, LFCN-, LFCV-, LFHK-) and Kyocera AVX
(HF0DA, LP0AA, LP0DA, LP1EA, LP0805H, LP2816A) parts, plus MFHP-00021GSM2 and MFLP-00043GSM2. The filter models
(sim/integrated_filters, as_laid_rows, tx_path_12g) read them.

| part folder |
|---|
| `CBP-1400BD+` |
| `CBP-1423AF+` |
| `HF0DA0740A7` |
| `HFCG-440+` |
| `HFCG-650+` |
| `HFCG-880+` |
| `HFCN-440+` |
| `HFCN-650+` |
| `LFCG-1200+` |
| `LFCG-1400+` |
| `LFCG-1525+` |
| `LFCG-1575+` |
| `LFCG-1700+` |
| `LFCG-1800+` |
| `LFCG-225+` |
| `LFCG-320+` |
| `LFCG-360+` |
| `LFCN-1000+` |
| `LFCN-1450+` |
| `LFCN-1500+` |
| `LFCN-1525+` |
| `LFCN-1575+` |
| `LFCN-1700+` |
| `LFCN-1800+` |
| `LFCN-2000+` |
| `LFCN-225+` |
| `LFCN-320+` |
| `LFCN-490+` |
| `LFCV-1450+` |
| `LFHK-1000+` |
| `LFHK-1575+` |
| `LFHK-1800+` |
| `LFHK-320+` |
| `LP0805H1800ASTR` |
| `LP0AA0279A7` |
| `LP0AA1590A7` |
| `LP0AA1610A7` |
| `LP0DA1880A7` |
| `LP0DA1950A7` |
| `LP1EA0320A7` |
| `LP2816A1600SNTR` |
| `LP2816A1700SNTR` |
| `LP2816A1900SNTR` |
| `MFHP-00021GSM2` |
| `MFLP-00043GSM2` |

## 3D models (hardware/lib/DroneChirp.3dshapes/, gen/vendored/)

- `QTH-020-01-F-D-DP-A.stp`: Samtec's model of the SYZYGY QTH connector, from samtec.com (QTH series, 3D model).
- `SMA-TH_5P-L14.5-W6.0-H9.6_BWSMA-KWE-Z001.wrl` and `MMCX-TH_BWMMCX-KE.wrl`: LCSC/EasyEDA models of those
  connectors, from each part's LCSC page (EasyEDA 3D model).
- Without them, KiCad's 3D view and the README renders show those parts as bare pads, and `gen/library.py` reports
  the missing models.
- The `*_box.wrl` stand-ins and KiCad's own library models are ours or KiCad's, and are kept.

## Murata measured models

`datasheets/em_models/Murata_*`, Murata's terms forbid redistribution; they sit inside git-ignored datasheets/.
