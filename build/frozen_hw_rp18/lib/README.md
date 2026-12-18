# hardware/lib: everything the board is drawn with

Made by `gen/library.py`; do not edit by hand.

- `DroneChirp.kicad_sym`: KiCad's own symbols (flattened, so nothing points at a library you
  may not have), plus the ones drawn for this board in `gen/symbols.py` from the pin tables in
  `gen/pintables.py` (LMX2572, NB7V52M, ADCLK944, LTC6957-2, LMK1D1204, LTC5582, PE43711,
  TPS7A94, the ETC1-1-13 balun, the SYZYGY TXR-2 connector, a SOT-89 gain block; rev B's PE42540,
  ADL5904, LTC6957-1, HD3SS3212, BGA524N6, the SAW and LTCC filters, the shield, U.FL and GH jacks).
- `DroneChirp.pretty/`: KiCad's own footprints, and those from `gen/footprints.py`: the SMA and
  MMCX (CostasLink's), the Samtec QTH (Opal Kelly's template), the balun (MACOM's land pattern),
  the TMP117 without its pad; rev B's PE42540 LGA-32, the LFCG on PL-429, the LFCV on PL-307, the Knowles notches,
  the B8666, the Murata 1109 SAW, TI's RKS0020A and the shield can's land.
- `DroneChirp.3dshapes/`: KiCad's models, the vendored ones, and plain boxes where KiCad names a
  model it never drew (`STAND_IN`).

Licences: KiCad's libraries are CC-BY-SA 4.0 with the KiCad libraries' exception (using them in
a design does not put the design under CC-BY-SA).  The rest is this project's (`LICENSE`).
