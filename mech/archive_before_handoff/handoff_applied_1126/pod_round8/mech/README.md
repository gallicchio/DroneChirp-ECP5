# DroneChirp-TXR thermal cover (round eight)

Two printed half-shells close over the regulated zone (y 24.3-144.0), top and bottom. Each is lined with foam: 3 mm
in the roof, 6 mm in the floor. Two zip ties in the grooves across them hold them together.

- **Capped ports:** the zone's test points (four MMCX on top, five under the board) and the pMCU's Tag-Connect (J403)
  have printed caps, so they can be probed and programmed with the cover on.
- **What the model assumes:** `sim/thermal.py`'s "cover" cases assume this cover, as h 4 W/m2 K over the zone. Where
  it differs is under "Thermal".
- **Fit it for calibration too.** The cover is part of what the lab calibration measures. Fit it, with the caps,
  gaskets and foam glands in, for every calibration run as well as in flight.

![assembly](../docs/images/revb/mech/cover_assembly.png)

## What changed from round seven

The mech agent ported DroneChirp-ECP5's cover to the pod, 2026-11-26.

1. **The roof is 11.8 mm inside; it was 7.0.** The GNSS jacks J701/J801 (BWSMA-KWE-Z001) stand 9.65 mm, and their
   plugs' 8 mm nuts reach z 11.12. The check on round seven's STLs found each jack 2.65 mm into the roof.
2. **The end walls drop tongues through the slots.** Each tongue goes through the slot's milled pieces to the board's
   mid-plane, 0.3 mm from the slot's sides and 1.0 mm from its ends.
   - Each end wall is then open only over the bridges: 43 mm of the cold end's width and 27 mm of the jack end's,
     1.0 mm high. A sponge gasket closes those runs.
   - Round seven's end walls stood 1 mm off the board across 77.5 mm: four slits into the zone.
3. **The bottom is 8.0 mm deep with 6 mm of foam;** it was 5.0 and 3. This is the same cross-section as the ECP5's
   zone.
4. **Ports with caps over the ten test points.** Round seven covered them, so probing meant taking the cover off, and
   with it the calibration conditions.
5. **The ledge is a 1.5 mm foot chamfered into a 1.6 mm wall.** Round seven's ran the wall's full height.
6. **The scad now produces right-handed STLs.** It draws in the board's frame (y down the board, left-handed with
   z up) and mirrors y. Round seven drew directly in the board's frame, which was harmless only while its cover was
   symmetric.
7. **A check against the placement** (`check_cover.py`, from the ECP5's), with the clearance per part and per mating
   plug.

Unchanged from round seven:

- 1.6 mm walls 0.25 mm clear of the board's edge;
- a 1.2 mm bearing ledge along the long edges;
- skirts to the mid-plane;
- 10 mm-class SMA notches (now 10.4);
- 1.0 mm over the bridges' parts;
- zip ties, not screws: nothing is screwed into the zone, and the pod's holes are all outside it;
- PETG or ASA.

## Build

```
python3 mech/build.py           # board.scad from the placement, the STLs, the check, the renders and figures
python3 mech/check_cover.py     # the check alone: exit 1 on any interference (report in mech/check_cover.txt)
python3 mech/thermal_cover.py   # the thermal acceptance with the cover's h (no change to the model)
```

`MECH_PLACEMENT` selects another placement; the default is `build/placement.json`, with U712/U812 and Pod fix
agent 2's moves. `MECH_ROOT` and `MECH_IMG` let the scripts run from outside the repo.

## The check (check_cover.txt): PASS

| | |
|---|---|
| Smallest part clearance | 0.22 mm |
| Smallest mating clearance | 0.53 mm: the GNSS plugs' nuts in their 10.4 mm notches; the nut's back face is 0.58 mm from the cold-end wall |
| The test points' plugs through their 7 mm ports (top and floor) | 0.76 mm |
| J403's TC2030 plug through its 11.6 x 8 port | 0.80 mm |
| The zone | roof and floor closed but for the ten ports; end walls 100 % closed at the tongues; side walls open only at the GNSS notches (118.8 mm² each, a fitted nut fills 55.4) |
| Foam cut-outs | the ports; J701/J801's bodies (roof); the bottom jacks J102-J104, J702, J802 and the BCP56s (floor) |

The same check on round seven's STLs failed in 11 places:

- J701 and J801 each 2.65 mm into the roof;
- the nine MMCX test points under a closed cover (by design then);
- the 77.5 mm slits under all four end walls.

## Bill of materials, and how to fit it

| # | Part | Material, size | Qty | Fitting |
|---|---|---|---:|---|
| 1 | Top shell, bottom shell | PETG or ASA, printed solid, roof/floor down, no supports | 1 + 1 | |
| 2 | Port caps (`cover_caps.stl`) | the same, flange down | 10 | In every port for flight and calibration. Take one out to probe (with a straight MMCX plug) or to program. |
| 3 | Roof foam | closed-cell PE, 3 mm, 80.5 x 116.5 mm | 1 | Cut 6.3 mm round each top port, 11 x 7 for J403, and round J701/J801's bodies. |
| 4 | Floor foam | closed-cell PE, 6 mm, 80.5 x 116.5 mm | 1 | Cut 6.3 mm round each floor port, round the five bottom MMCX jacks and the BCP56s. |
| 5 | **End-wall gaskets** | soft closed-cell silicone or EPDM sponge, 2 x 2 mm, adhesive on one side | 43 + 27 mm a shell (the runs `check_cover.txt` lists) | Under each end wall where it stands 1.0 mm off the board. The tallest part under them is U413, 0.78 mm. **The heater budget depends on these.** |
| 6 | **GNSS-jack foam glands** | closed-cell PE, 6 mm, 12 x 14 mm, 8 mm hole 7.3 mm from one 12 mm edge, slit to that edge | 2 | Round each GNSS plug's nut, pushed into its notch after the cable is on. **The heater budget depends on these.** |
| 7 | Zip ties | 3 mm | 2 | In the grooves at y 44 and 100. |

## Thermal (thermal_cover.txt)

These runs use `sim/thermal_layout.py`'s own forward solve on the accepted layout (`build/thermal_layout_revb.json`:
65 C, groups 0.15-1.8 W, 7.2 W in all), with h over the zone replaced per case. With no override it reproduces the
acceptance.

| h over the zone | Lab to prop wash | Lab to hot day | Hottest part | Prop-wash heaters |
|---|---:|---:|---:|---:|
| 4.0 (the model) | 1.39 C | 1.18 C | 80.6 C | 7.08 W of 7.2 |
| round seven's cover, by the same 1-D estimate (lab 3.87, flight 5.69) | 11.11 | 0.35 | 79.9 | **8.00 W: all four loops at their 2.0 W limit** |
| round eight (lab 3.20, flight 4.35) | 2.76 | 0.69 | 80.5 | 7.48 W |

- **The flight h is where the pod's budget bites.**
  - Round seven's cover (thin air gaps) would need more than the pod's 8 W hardware maximum.
  - Round eight needs 7.48 W, against the 7.2 W the layout was searched for.
  - Neither meets the 1.6 C acceptance with this heater layout.
- **No passive cover can give the model's single h of 4 in still air and in prop wash.** The model needs h_zone per
  case: lab 3.2, flight 4.35. The heater layout then needs searching again, with the budget question answered then.
  That is a model change, not made here.
- **The cover's leaks** (the gaskets' runs, the GNSS notches) are not in the model. The gaskets and glands are part of
  the cover.
- **The rest of the pod is bare and its holes are the Brain-1's**, so h outside the zone and the holes' path are as
  the model has them.

## Mass

| Item | Mass |
|---|---:|
| Shells and caps, printed solid in PETG | **60.5 g** (top 29.4 + bottom 27.0 + caps 4.2), from the STLs' 47.6 cm3 at 1.27 g/cm3 |
| The same in ASA | 51.0 g |
| Foam | about 2.5 g |
| Round seven, for comparison | 54.4 g (42.9 cm3) |

## Files

The files are the ECP5's, cut down for the pod's zone-only cover:

- `cover.scad`
- `board.scad` and `board_scad.py`
- `parts.py`, with the pod's footprints (the Samtec MMCX at 3.45 mm) and `model_boxes.json`
- `check_cover.py`
- `figures.py`
- `build.py`
- `thermal_cover.py`

The renders go in `docs/images/revb/mech/`.

![top plan](../docs/images/revb/mech/cover_top_plan.png)
![bottom plan](../docs/images/revb/mech/cover_bottom_plan.png)
![sections](../docs/images/revb/mech/cover_sections.png)
![GNSS 1 side](../docs/images/revb/mech/cover_gnss1_side.png)
![underside](../docs/images/revb/mech/cover_underside.png)
![caps](../docs/images/revb/mech/cover_caps.png)
