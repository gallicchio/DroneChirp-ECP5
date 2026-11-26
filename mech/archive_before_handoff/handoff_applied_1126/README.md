# Staging from the mech agent (2026-11-26): not part of this board's build

These are for the coordinator to apply. The mech agent's permissions cover only this repo's mech/ and
docs/images/ecp5/mech/, so it could not write them in place. Move or delete this folder once they are applied.

- **`pod_round8/`: the pod's cover, round eight.** It mirrors where each file goes in ~/pcbs/DroneChirp-TXR:
  - `mech/*` replaces the pod's mech/; delete its old cover.png;
  - `docs/images/revb/mech/*.png` are the renders.
  - Read `mech/README.md` first.
  - `check_round7_stls.txt` is the same check run on the pod's current round-seven STLs: 11 failures, including J701
    and J801 each 2.65 mm into the roof.
  - Re-run `python3 mech/build.py` in the pod's repo after copying: it regenerates board.scad from the then-current
    build/placement.json.
- **`DroneChirp-ECP5_library_models.patch`** (`cd ~/pcbs/DroneChirp-ECP5 && patch -p1 < ...`), touching gen/library.py
  and gen/footprints_board.py:
  - centres the XT30 stand-in box on its housing (it sat 9.0 mm off, on pad 1);
  - adds stand-in boxes for the RJ45 (J1101), the microSD (J1501), the Harwin cans and the baluns.
  - Re-run gen/library.py, then rebuild the board, so the PCB picks the models up.
- **`DroneChirp-TXR_library_models.patch`**, touching gen/library.py and gen/footprints.py:
  - the box writer's offset;
  - stand-in boxes for the Samtec MMCX-J-P-H-ST-SM1 (J102-J104, J702, J802), the cans and the baluns.
- Both patches were dry-run against the files as they stood at 2026-11-26 about 11:30. The edits are marked
  "(mech agent)".
