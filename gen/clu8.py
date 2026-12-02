"""clu8.py - the 8-layer clusters' planned copper (Layout agent 10's clusters helper, 2026-11-27; HANDOFF_ROUTING 17.c).

gen/routes.py adds these to its own lists on 8 layers (DRONECHIRP_CLU8, default 1; DRONECHIRP_CLU=0 lays none):
  ESC   -> CLU_ESC (DENSE_ESC's fields): (net, ref, pin, [corners as offsets from the pad], width, via size or None,
           guard box (x0, y0, x1, y1) the end must stand in, [(ref, pin, box) pads that must stand in their boxes]).
           An entry with a via is laid after the power stages (DENSE_LATE), one without before them (WALL_ESC); on the
           pad's own layer (F, or B for a bottom part); only while the net is in pieces; exactly clear, else refused
           and named in the log.
  LINES -> CLU_LINES: (net, router layer, points, widths to try, [(ref, pin, box) ...]), laid after DENSE_LATE (so
           the ESC vias stand) while the net is in pieces; router layers 0 F, 1 In2, 2 B, 3 In5, 4 In4.
  GND   -> CLU_GND: (x, y, via size, [(ref, pin, box) ...]): the fast vias' ground return vias (launch_check
           --return-vias: a GND via within 1.0 mm of every fast-net via), laid after CLU_LINES.
Every entry is keyed on build/pl_tap19.json (or later) by its own parts' pads, so pl_tap18 and older build as before.
Board mm in the placement's frame, y grows south.  Placements: build/la10/clu/make_pl_tap19.py.
"""

SMALL_VIA = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # routing.SMALL_VIA (DRONECHIRP_SVIA)
VIA = (0.45, 0.25)               # routing.VIA


def _box(x, y, m=0.05):
    return (round(x - m, 3), round(y - m, 3), round(x + m, 3), round(y + m, 3))


# pl_tap19's mark: U1205 (the USB CC TVS) 1.2 mm west, pin 5 (USB_CC2) at (42.712, -70.80)
_PL19 = ("U1205", "5", _box(42.712, -70.80))

_DLY = [_PL19, ("C151", "2", _box(47.218, 74.25)), ("U105", "4", _box(42.438, 123.25)), ("R150", "1", _box(45.05, 123.25))]

_OUT = [_PL19, ("U104", "9", _box(51.462, 66.55)), ("J106", "1", _box(56.5, 64.5))]

ESC = [
    # USB_CC2 at U1205.5: at (43.91, -70.80) (pl_tap18) the pin stood between U1202.10's GND line and USB_DM_F's line
    # (x 43.2 / 44.6) under USB_DM's A7-B7 jumper (y -71.75), with no via spot (the 0.385 mm novia ring round the pin
    # and the jumper's clearance leave none): walled in on every board.  pl_tap19 stands U1205 1.2 mm west (R1204 and
    # TP1201 with it), the pin right under J1201.B5: north out of the pin and 45 degrees into B5 on F, west of A8
    ("USB_CC2", "U1205", "5", [(0.0, -0.75), (-0.462, -1.212), (-0.462, -1.40)], 0.15, None,
     _box(42.25, -72.20), [_PL19, ("J1201", "B5", _box(42.25, -72.645))]),
    # ---- DLY_IN (RFoutB's DC blocks C150/C151 in the clock column -> U105 IN+/IN- on the bottom, 50 mm south), both
    # ends and the run together: the clock-column end had no via spot west of C151 (+5V_HEAT's 1.0 mm B trunk under
    # C151.2, +3V3_RF's 0.6 mm B diagonal under C150.2, +2V5_SMP's 1.5 mm In4 trunk at x 47.75), and the U105 end was
    # walled by DLY_VBB (pin 6 -> C152 -> R150.2 / R151.2 round R151.1).  Clock end: on F east of the In4 trunk to a
    # pair of 0.3 mm vias 0.6 mm apart (P (48.90, 74.25), N (48.90, 73.65): at 0.5 mm the grid's novia disc of the
    # first refused the second, la10_c1/c2); the run on In5 (LINES); U105 end: two vias on the pins'
    # lines (P (44.20, 123.25), N (43.60, 123.75): N's 0.6 mm nearer the pin, so its GND via has a spot 0.9 mm off), R150.1
    # straight on, R151.1 under R150 (y 123.85) as
    # Layout agent 9's entry; DLY_VBB planned whole round it (pin 6 -> C152.2, C152.2 and R151.2 to vias joined on In2,
    # R150.2 -> R151.2 north of R151.1)
    ("DLY_IN_P", "C151", "2", [(1.682, 0.0)], 0.15, SMALL_VIA, _box(48.90, 74.25), [_PL19, ("C151", "2", _box(47.218, 74.25))]),
    ("DLY_IN_N", "C150", "2", [(1.483, 0.0), (2.633, 1.15), (3.083, 1.15)], 0.15, SMALL_VIA, _box(48.90, 73.65),
     [_PL19, ("C150", "2", _box(45.817, 72.50)), ("C151", "2", _box(47.218, 74.25))]),
    ("DLY_IN_P", "U105", "4", [(1.762, 0.0)], 0.15, SMALL_VIA, _box(44.20, 123.25), [_PL19, ("R150", "1", _box(45.05, 123.25))]),
    ("DLY_IN_P", "R150", "1", [(-0.85, 0.0)], 0.15, None, _box(44.20, 123.25), [_PL19, ("U105", "4", _box(42.438, 123.25))]),
    ("DLY_IN_N", "U105", "5", [(1.162, 0.0)], 0.15, SMALL_VIA, _box(43.60, 123.75), [_PL19, ("R151", "1", _box(47.25, 124.45))]),
    ("DLY_IN_N", "R151", "1", [(-0.6, -0.6), (-3.55, -0.6), (-3.65, -0.7)], 0.15, None, _box(43.60, 123.75),
     [_PL19, ("U105", "5", _box(42.438, 123.75)), ("R150", "1", _box(45.05, 123.25)), ("C152", "2", _box(45.06, 124.50))]),
    ("DLY_VBB", "U105", "6", [(2.39, 0.0), (2.52, 0.13)], 0.15, None, _box(44.958, 124.38),
     [_PL19, ("C152", "2", _box(45.06, 124.50))]),
    ("DLY_VBB", "C152", "2", [(0.0, 0.70)], 0.15, SMALL_VIA, _box(45.06, 125.20), [_PL19, ("C152", "2", _box(45.06, 124.50))]),
    ("DLY_VBB", "R151", "2", [(0.68, 0.0)], 0.15, SMALL_VIA, _box(48.95, 124.45), [_PL19, ("R151", "2", _box(48.27, 124.45))]),
    ("DLY_VBB", "R150", "2", [(0.15, 0.15), (1.53, 0.15), (2.20, 0.82), (2.20, 1.20)], 0.15, None, _box(48.27, 124.45),
     [_PL19, ("R151", "2", _box(48.27, 124.45))]),
    # ---- U104's east side, OUT1 (pins 12 N / 11 P), planned with OUT0 (10 N / 9 P) in view: the pins face J106 (THT, its GND
    # pads' west edge x 54.45) across +5V_HEAT's 1.0 mm B trunk (x 52.7-53.7, y 53.9-67.5); on F/B the four legs had one
    # way out between them and OUT1_P (pin 11, the inner pin) was walled in every board (la10_c0, pl_tap18: OUT0 laid
    # coupled on F/B, OUT1 not).  OUT1 drops at two 0.3 mm vias in the one via column east of the trunk (x 54.04:
    # 0.19 mm to the trunk on B, 0.41 to J106's pads): pin 11 straight out, pin 12 45 degrees up to y 64.45; then In5
    # (LINES).  OUT0 is left to the coupled pass (the column south of y 66.9 stays open for it): with all four planned
    # (la10_c2) no GND via could stand 0.85-1.0 mm from each of the four vias under the 8-layer antipad rule
    ("Net-(U104-OUT1_N)", "U104", "12", [(1.938, 0.0), (2.538, -0.60), (2.578, -0.60)], 0.15, SMALL_VIA,
     _box(54.04, 64.45), [_PL19, ("J106", "2", (54.0, 62.0, 58.5, 67.0))]),
    ("Net-(U104-OUT1_P)", "U104", "11", [(2.578, 0.0)], 0.15, SMALL_VIA, _box(54.04, 65.55), [_PL19]),
]

LINES = [
    # DLY_IN on In5, 0.12 mm legs, P on the right of the way throughout (P north at U105): east out of the clock-column
    # vias (the only via column there, x 48.81-49.09, between In4's +2V5_SMP trunk and +3V3_RF hop), south past the
    # GND via column at x 48.885, south-west under the trunk to x 47.20 / 47.50, 0.5 mm west round the +3V3 / +3V3_RF
    # vias at y 96-98 to 46.70 / 47.00, back east at y 119 past the +3V3 via (46.60, 120.60), then south-west and west
    # into the U105-end vias.  Every corner on the router's 0.1 mm grid (a 0.12 mm line's cells are the grid points
    # within 0.06 mm of it: two segments meeting off the grid shared no cell and the router saw two pieces, la10_c2),
    # so the legs are 0.30 mm apart on the straights (0.18 mm gap, about 103 ohm) and 0.28 mm on the diagonals
    ("DLY_IN_P", 3, [(48.90, 74.25), (49.40, 74.25), (49.40, 77.10), (47.20, 79.30), (47.20, 97.00), (46.70, 97.50),
                     (46.70, 118.70), (47.10, 119.10), (47.10, 120.80), (44.70, 123.20), (44.20, 123.20)], (0.12,), _DLY),
    ("DLY_IN_N", 3, [(48.90, 73.65), (49.70, 73.65), (49.70, 77.20), (47.50, 79.40), (47.50, 97.10), (47.00, 97.60),
                     (47.00, 118.60), (47.40, 119.00), (47.40, 120.90), (44.60, 123.70), (43.60, 123.70), (43.60, 123.75)],
     (0.12,), _DLY),
    # DLY_VBB's two groups (pin 6 / C152.2 south of DLY_IN_N's line, R150.2 / R151.2 north and east of it) on In2
    ("DLY_VBB", 1, [(48.95, 124.45), (48.20, 125.20), (45.06, 125.20)], (0.2, 0.15), _DLY),
    # U104's OUT1 / OUT0 on In5 from the via column west over the trunk, then north as two pairs (OUT1 east; 0.30 mm
    # pitch, corners on the router's grid as DLY_IN's), east of +3V3_RF's In5 hop (x 51.5-52.7, y 59.6-67.0; OUT0_P
    # 0.24 mm clear)
    # and west of J106's pads, out of the fence to y 58.6 (inside HOP_KEEP_BOX: the hops widen outside it after the run reservation), where the router takes them on (bb nets: In5 in TOP's
    # costs; ROUTE_PAIRS keeps the coupled pass to F/B)
    ("Net-(U104-OUT1_N)", 3, [(54.04, 64.45), (53.90, 64.45), (53.90, 58.60)], (0.12,), _OUT),
    ("Net-(U104-OUT1_P)", 3, [(54.04, 65.55), (53.60, 65.55), (53.60, 58.60)], (0.12,), _OUT),
]

GND = [
    # (Layout agent 10's 8-layer antipad rule, 17:00: a fast via planned on an inner layer is holed 0.6-0.8 mm on the
    # layers it does not join, so its GND via stands 0.85-1.0 mm from it and 0.85 mm or more from every other fast via)
    # DLY_IN: clock end N 0.90 / P 1.44 and P 0.90 / N 1.50; U105 end P 0.90 / N 1.52 and N 0.90 / P 1.52
    (49.40, 72.90, SMALL_VIA, _DLY), (48.90, 75.15, SMALL_VIA, _DLY), (44.20, 122.35, SMALL_VIA, _DLY),
    (43.55, 124.65, SMALL_VIA, _DLY),
    # U104's OUT1: N's between J106's two west GND pads (0.91 / 1.43 mm), P's in the via column (0.90 / 2.00 mm)
    (54.95, 64.50, SMALL_VIA, _OUT), (54.04, 66.45, SMALL_VIA, _OUT),
]
