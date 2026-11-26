"""PARITY P26 (S3's PDN check, approved by the coordinator 2026-11-26; docs/SIMULATION_PLAN.md section 5): every CML,
LVPECL or PLL supply pin has its 100 pF and its 100 nF within 1 mm (same side, or directly beneath on a shared via), and
a 1 uF beside each flip-flop.  S3 found this board's (the pod's copy) at 3.8-10 mm: 12-29 ohm at 1 GHz at the pins.

NEW: the capacitors added for it (the RF fork of the layout rework agent, 2026-11-26), drawn as one block on the
telemetry sheet (gen/sch_telem.py) with fixed references above the sheet's own, so no other reference moves:
(ref, part key, rail, chip, pin it serves).
PINS: every such supply pin and the capacitors that serve it, old and new, in placement order (smallest value nearest),
for gen/placement.py's p26 placer.

"1 uF per flip-flop pair": the transmit pair stands 52 mm apart (U201 left edge, U301 right edge) and the GNSS samplers
12 mm apart, so one capacitor cannot serve a pair; one beside each NB7V52M (five), the monitor sampler U1403 included.
"""

NEW = [
    # the LMX2572's six supply pins (its sheet draws 100 nF on 7, 11, 21 and 1 uF on 15, 26, 37): a 100 pF on each, and
    # a 100 nF where it had only the 1 uF
    ("C1463", "C 100pF", "+3V3_PLL", "U102", "7"),
    ("C1464", "C 100pF", "+3V3_PLL", "U102", "11"),
    ("C1465", "C 100pF", "+3V3_PLL", "U102", "15"),
    ("C1466", "C 100nF", "+3V3_PLL", "U102", "15"),
    ("C1467", "C 100pF", "+3V3_PLL", "U102", "21"),
    ("C1468", "C 100pF", "+3V3_PLL", "U102", "26"),
    ("C1469", "C 100nF", "+3V3_PLL", "U102", "26"),
    ("C1470", "C 100pF", "+3V3_PLL", "U102", "37"),
    ("C1471", "C 100nF", "+3V3_PLL", "U102", "37"),
    # 1 uF beside each NB7V52M's VCC (pin 12)
    ("C1472", "C 1uF", "+2V5_CML", "U201", "12"),
    ("C1473", "C 1uF", "+2V5_CML", "U301", "12"),
    ("C1474", "C 1uF", "+2V5_SMP", "U710", "12"),
    ("C1475", "C 1uF", "+2V5_SMP", "U810", "12"),
    ("C1476", "C 1uF", "+2V5_SMP", "U1403", "12"),
]

# (chip, pin) -> capacitors, smallest first (the 100 pF nearest the pin), then the 1 uF if any
PINS = {
    ("U102", "7"): ["C1463", "C107"],
    ("U102", "11"): ["C1464", "C108"],
    ("U102", "15"): ["C1465", "C1466", "C109"],
    ("U102", "21"): ["C1467", "C110"],
    ("U102", "26"): ["C1468", "C1469", "C111"],
    ("U102", "37"): ["C1470", "C1471", "C112"],
    ("U103", "8"): ["C126", "C127"],
    ("U103", "13"): ["C128", "C129"],
    ("U1401", "8"): ["C1408", "C1409"],
    ("U1401", "13"): ["C1410", "C1411"],
    ("U201", "12"): ["C205", "C206", "C1472"],
    ("U301", "12"): ["C305", "C306", "C1473"],
    ("U710", "12"): ["C720", "C721", "C1474"],
    ("U810", "12"): ["C820", "C821", "C1475"],
    ("U1403", "12"): ["C1418", "C1419", "C1476"],
}

# the FPGA's core bulk (coordinator, 2026-11-26, from S3: +1V2 at 0.19 ohm at 56 kHz against Lattice's 48 mohm): two
# 22 uF X5R 0805 on +1V2 near the VCC balls, drawn on the FPGA sheet (gen/sch_fpga.py), placed by gen/place_digital.py
CORE_BULK = [("C1086", "C 22uF", "+1V2"), ("C1087", "C 22uF", "+1V2")]

# each pin's rail (the planned copper's net)
RAIL = {k: ("+3V3_PLL" if k[0] == "U102" else "+2V5_CML" if k[0] in ("U103", "U201", "U301") else "+2V5_SMP") for k in PINS}
