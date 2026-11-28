"""The heater sheet (A3): three linear heater loops and four TMP117s.

Each loop: the pMCU's PWM (HEATn_SET), gated by THERM_N (any TMP117 over its limit cuts every heater, in hardware),
filtered by two RC poles and scaled to 0-0.50 V; a TLV9064 op-amp (on +5V_HEAT) drives a BSP295 N-MOSFET's gate through
220 ohm so that the 1 ohm source resistor carries the set point as current (0-0.50 A); the drain pulls that current from
+5V_HEAT through five 1.5 ohm 2512 resistors (1.9 W at full current), which are the heater.  DroneChirp-ECP5
(2026-11-25): 0.50 A and 1.5 ohm, not the pod's 0.40 A and 2 ohm, so a group gives up to 2.5 W (the heater search's
prop-wash need; this board has its own heater buck, docs/LAYOUT.md "Thermal").  Linear, not switched: no heater edges
near the RF; the transistor's own heat (up to 0.74 W) lands in the zone too.  HEATn_I reads the source back.
References 5xx.

2026-11-27 (the coordinator's decision, docs/THERMAL.md 11): the BSP295 on the BCP56's SOT-223 footprint (G D S where it
had B C E) and U501 on +5V_HEAT, not +3V3.  The BCP56 at its hFE minimum, 25, needed 20-24 mA of base current through
100 ohm, more than the op-amp on 3.3 V could give; the MOSFET takes none, and at its highest threshold, cold, its gate
needs about 4.0 V for 0.60 A (3.8 V for 0.50 A), which the op-amp on +5V_HEAT gives.  220 ohm, not 100, keeps the
loop's phase margin where the BCP56's was (47 -> 57 deg at the op-amp's typical corner).  Each transistor needs about
10 x 10 mm of collector (drain) pour on B.Cu for its junction (the layout's).

DRONECHIRP_HEATER=1r2 (opt-in, 2026-11-27, docs/STACK_8LAYER_PLAN.md 3 item 17; the same name selects it in sim/ and
firmware/): five 1.2 ohm 2512s and the divider's 7.5 k, 0-0.60 A, up to 3.0 W a group (on 8 layers loops 1-2 reached
2.5 W in prop wash); the BSP295 then dissipates up to 0.89 W.  Unset or "1r5": the 1.5 ohm strings.  The source sense
is the 0.75 W 1206 in both.  Not for release (the coordinator, 2026-11-27).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, hpart, vpart, gnd, flag, W, J, label, note, title, box, series, down, up

GROUPS = [("1", "its sites and sensor from sim/thermal_layout.py (sim/THERMAL_LAYOUT.md)"),
          ("2", "its sites and sensor from sim/thermal_layout.py"),
          ("3", "its sites and sensor from sim/thermal_layout.py"),
          ("4", "its sites and sensor (U508) from sim/thermal_layout.py: the zone at 80 x 82 mm needs about 6.5 W in "
                "prop wash, more than three groups give")]


def hier(x, y, name, shape, rot):
    U.S.hlabel(x, y, name, shape=shape, rot=rot)


def loop(n, yc, unit, where, gate=None):
    """Heater loop n with its set-point row just above yc; the op-amp unit `unit` of U501; its gate U50(n+1), or
    `gate` (loop 4's is U509: U505-U508 are the TMP117s)."""
    title(20, yc - 30, "Heater group %s: %s" % (n, where), size=1.6)
    ys = yc - G
    # the gate: HEATn_SET AND THERM_N
    g = U.part_at_pin("LVC1G08", gate or "U50%d" % (1 + int(n)), "1", 45.72, ys)
    W((30.48, ys), g.pin("1"))
    hier(30.48, ys, "HEAT%s_SET" % n, "input", 180)
    bx, by = g.pin("2")
    W((bx, by), (bx - 7.62, by))
    label(bx - 7.62, by, "THERM_N", justify="right bottom")
    flag("+3V3", *g.pin("5"))
    gnd(*g.pin("3"))
    ox, oy = g.pin("4")
    # the filter: 16.9 k, 1 uF, 16.9 k, 1 uF || 6.04 k: 3.3 V of PWM -> 0.500 V (6.04 / 39.84; 1r2's 7.5 k: 0.599 V),
    # poles near 10 Hz
    a, b = series("R 16.9k", ox + 7.62, oy)
    W((ox, oy), a)
    n1 = b[0] + 5.08
    W(b, (n1, oy))
    J(n1, oy)
    down("C 1uF", n1, oy, text="right")
    a, b = series("R 16.9k", n1 + 10.16, oy)
    W((n1, oy), a)
    n2 = b[0] + 5.08
    W(b, (n2, oy))
    J(n2, oy)
    down("C 1uF", n2, oy, text="right")
    W((n2, oy), (n2 + 7.62, oy))
    J(n2 + 7.62, oy)
    down(ST["div"], n2 + 7.62, oy, text="right")
    xo = n2 + 22.86
    op = part("TLV9064", "U501", xo, yc, unit=unit, ref_at=(xo + 2.54, yc - 7.0), hide_value=True)
    px, py = op.pin({1: "3", 2: "5", 3: "10", 4: "12"}[unit])
    nx, ny = op.pin({1: "2", 2: "6", 3: "9", 4: "13"}[unit])
    qx, qy = op.pin({1: "1", 2: "7", 3: "8", 4: "14"}[unit])
    W((n2 + 7.62, oy), (n2 + 12.7, oy), (n2 + 12.7, py), (px, py))
    # the output: 220 ohm into the BSP295's gate (2026-11-27; 100 ohm into the BCP56's base before)
    a, b = series("R 220 TF", qx + 7.62, qy, above=True)
    W((qx, qy), a)
    q = U.part_at_pin("BSP295", "Q50%d" % int(n), "1", b[0] + 2.54, qy)
    W(b, q.pin("1"))
    (cx, cy), (ex, ey) = q.pin("2"), q.pin("3")
    # compensation: 1 nF from the output to the inverting input, under the op-amp
    xt = qx + 2.54
    J(xt, qy)
    yk = qy + 7.62
    xl = nx - 2.54
    W((xt, qy), (xt, yk))
    a, b = series("C 1nF C0G", (xt + xl) / 2, yk, above=False)
    W((xt, yk), b)
    W(a, (xl, yk))
    W((nx, ny), (xl, ny), (xl, yk))
    J(xl, yk)
    # the source: HEATn_I out, the 1 ohm sense resistor down, the 1 k feedback back along a row below
    yi, yf = ey + 5.08, ey + 10.16
    W((ex, ey), (ex, yf))
    J(ex, yi)
    W((ex, yi), (ex + 12.7, yi))
    hier(ex + 12.7, yi, "HEAT%s_I" % n, "output", 0)
    J(ex, yf)
    down("R 1 1206 0.75W", ex, yf, text="right")
    a, b = series("R 1k", (ex + xl) / 2, yf, above=False)
    W((ex, yf), b)
    W(a, (xl, yf), (xl, yk))
    # the drain: five 1.5 ohm (1r2: 1.2 ohm) 2512 in series up to +5V_HEAT
    yh = cy - 7.62
    W((cx, cy), (cx, yh))
    x = cx
    for k in range(5):
        a, b = series(ST["r"], x + 6.35, yh)
        W((x, yh), a)
        x = b[0]
    W((x, yh), (x + 2.54, yh))
    flag("+5V_HEAT", x + 2.54, yh)                    # the heaters' own mux (power sheet)


def sensors():
    x0, y0 = 330.2, 55.88
    title(x0 - 40, y0 - 30, "Temperature: four TMP117 (+-0.1 C) on the sensors' I2C bus", size=1.6)
    where = [("0x48", "GND", "loop 1's sensor"), ("0x49", "+3V3", "loop 2's sensor"),
             ("0x4A", "SNS_SDA", "loop 3's sensor"), ("0x4B", "SNS_SCL", "loop 4's sensor")]
    for k, (addr, add0, what) in enumerate(where):
        y = y0 + k * 45.72
        s = part("TMP117", "U5%02d" % (5 + k), x0, y)
        for pin, net in (("6", "SNS_SDA"), ("1", "SNS_SCL")):
            px, py = s.pin(pin)
            W((px, py), (px - 12.7, py))
            hier(px - 12.7, py, net, "bidirectional", 180)
        ax, ay = s.pin("4")
        if add0 == "GND":
            W((ax, ay), (ax - 2.54, ay))
            gnd(ax - 2.54, ay)
        elif add0 == "+3V3":
            W((ax, ay), (ax - 2.54, ay))
            flag("+3V3", ax - 2.54, ay)
        else:
            W((ax, ay), (ax - 12.7, ay))
            hier(ax - 12.7, ay, add0, "bidirectional", 180)
        U.decouple(*s.pin("5"), ["C 100nF"], [U.nref("C")], "+3V3", pitch=7.62)
        gnd(*s.pin("2"))
        rx, ry = s.pin("3")
        W((rx, ry), (rx + 10.16, ry))
        label(rx + 10.16, ry, "THERM_N")
        U.S.text(rx + 4, y + 7, "%s: %s" % (addr, what), size=1.27)
    # pulls
    yp = y0 + 4 * 45.72 - 10.16
    for k, (net, kind, key) in enumerate((("SNS_SCL", "h", "R 4.7k"), ("SNS_SDA", "h", "R 4.7k"), ("THERM_N", "l", "R 10k"))):
        x = x0 - 30.48 + k * 25.4
        W((x - 10.16, yp), (x, yp))
        if kind == "h":
            hier(x - 10.16, yp, net, "bidirectional", 180)
        else:
            label(x - 10.16, yp, net, justify="right bottom")
        up(key, x, yp, "+3V3", text="right")
    # THERM_N to the pMCU too
    W((x0 + 30.48, yp), (x0 + 40.64, yp))
    label(x0 + 30.48, yp, "THERM_N", justify="right bottom")
    hier(x0 + 40.64, yp, "THERM_N", "output", 0)
    note(x0 - 40, yp + 14, "THERM_N: the four ALERT outputs (open drain) wired together, 10 k up.  The pMCU writes each "
         "TMP117's limits into its EEPROM once (therm mode, 85 C / 80 C), so from then on any sensor over 85 C cuts "
         "every heater's PWM at the gates, with no firmware running (a crashed pMCU, the bootloader).  The pMCU reads "
         "THERM_N too.", cols=48)


def monitors():
    """Four more thermometers for telemetry, not control: TMP1075 (+-1 C max, 0.0625 C steps) at 0x4C-0x4F (A2 high), on
    the same bus.  They show the gradients the loops do not regulate: the cold end, each filter bank, the far end."""
    x0, y0 = 480.06, 55.88
    title(x0 - 40, y0 - 30, "Temperature telemetry: four TMP1075 (0x4C-0x4F) where the loops do not look", size=1.6)
    where = [("0x4C", ("GND", "GND"), "the cold end, by the regulators (outside the zone)"),
             ("0x4D", ("GND", "+3V3"), "channel A's filter bank"),
             ("0x4E", ("+3V3", "GND"), "channel B's filter bank"),
             ("0x4F", ("+3V3", "+3V3"), "the far end, by the jacks (outside the zone)")]
    for k, (addr, (a1, a0), what) in enumerate(where):
        y = y0 + k * 45.72
        s = part("TMP1075", "U%d" % (510 + k), x0, y)
        for pin, net in (("1", "SNS_SDA"), ("2", "SNS_SCL")):
            px, py = s.pin(pin)
            W((px, py), (px - 12.7, py))
            hier(px - 12.7, py, net, "bidirectional", 180)
        U.S.nc(*s.pin("3"))
        for pin, net, dx in (("5", "+3V3", 5.08), ("6", a1, 12.7), ("7", a0, 20.32)):     # staggered: flags clear of grounds
            px, py = s.pin(pin)
            W((px, py), (px + dx, py))
            if net == "GND":
                gnd(px + dx, py)
            else:
                flag(net, px + dx, py)
        U.decouple(*s.pin("8"), ["C 100nF"], ["C%d" % (530 + k)], "+3V3", pitch=7.62)
        gnd(*s.pin("4"))
        U.S.text(x0 + 30, y + 9, "%s: %s" % (addr, what), size=1.27)


def opamp_rest():
    """U501's power unit (its four amplifiers are the four loops)."""
    x, y = 330.2, 280.0
    p = part("TLV9064", "U501", x, y, unit=5, text="hide")
    U.decouple(*p.pin("4"), ["C 100nF"], [U.nref("C")], "+5V_HEAT", pitch=7.62)      # 2026-11-27: the gates need ~4 V
    gnd(*p.pin("11"))
    U.S.text(x - 10, y - 18, "U501: its supply, +5V_HEAT (its four amplifiers drive the four heater groups' gates)", size=1.27)


# each loop's TLV9064 section (1 A, 2 B, 3 C, 4 D), by where the loop's lines go on the board (2026-11-25, approved:
# CLAUDE_CODE_CHAT.md Prompt 32): the op-amp lies with pins 1-7 (A, B) facing south, toward the feedback resistors,
# and 8-14 (C, D) north; A's output is pin 1 at the west end, B's pin 7 at the east end, C's pin 8 east, D's pin 14
# west.  Loop 1's transistor (Q501) is north-east: C.  Loop 2's (Q502) south-west: A.  Loop 3's (Q503) south-east: B.
# Loop 4's (Q504) west: D, as before.  Until 2026-11-25 loop n had section n, and loop 1's output and loop 3's ran
# round the chip.  Net names: HEATn_SET, HEATn_I and THERM_N are unchanged; only the unnamed Net-(U501x-...) move.
UNIT = {"1": 3, "2": 1, "3": 2, "4": 4}

# the heater strings (DRONECHIRP_HEATER, as sim/thermal.py reads it): the string's resistor, the divider's bottom
# resistor, the full scale, the string's power and the pass device's worst point at 5.0 V, I (5 V - I (R_string + 1 ohm))
STRINGS = {"1r5": dict(r="R 1.5 2512", ohm="1.5", div="R 6.04k", div_k="6.04", fs="0.50", p_str="1.9",
                       q="0.74 W at 0.29 A"),
           "1r2": dict(r="R 1.2 2512", ohm="1.2", div="R 7.5k", div_k="7.5", fs="0.60", p_str="2.2",
                       q="0.89 W at 0.36 A")}
HEATER_STRING = os.environ.get("DRONECHIRP_HEATER") or "1r5"
if HEATER_STRING not in STRINGS:
    raise SystemExit("DRONECHIRP_HEATER=%s: expected one of %s" % (HEATER_STRING, ", ".join(STRINGS)))
ST = STRINGS[HEATER_STRING]


def build(S):
    U.begin(S, ref_base=500)
    title(20, 18, "Heaters and sensors: the regulated zone's four loops and four thermometers", size=3.0)
    for k, (n, where) in enumerate(GROUPS[:3]):
        loop(n, 68.58 + k * 66.04, UNIT[n], where)
    sensors()
    opamp_rest()
    loop("4", 68.58 + 3 * 66.04, UNIT["4"], GROUPS[3][1], gate="U509")      # drawn last: no earlier reference moves
    monitors()
    note(250, 330, "Each loop holds HEATn_I (V across 1 ohm) at its set point: 0-%s A, 0-%s W in the five %s ohm "
         "resistors.  The pMCU closes the temperature loop (65 C, firmware/heater.c) by moving the set points; "
         "HEATER_MAX_MW caps the sum (9 W, firmware/src/config.h: the four groups' prop-wash need with margin, docs/LAYOUT.md; at most 2.0 A of +5V_HEAT in all at 4.5 V, the heaters' own buck and mux, docs/POWER_BUDGET.md).  The BSP295 dissipates up to %s (5.0 V).  "
         "PWM off (pMCU in reset): %s k holds the set point at 0 V, the heaters off." % (
             ST["fs"], ST["p_str"], ST["ohm"], ST["q"], ST["div_k"]), cols=60)
