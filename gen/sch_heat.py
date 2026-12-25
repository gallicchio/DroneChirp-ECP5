"""The heater sheet (A3): three linear heater loops and four TMP117s.

Each loop: the pMCU's PWM (HEATn_SET), gated by THERM_N (any TMP117 over its limit cuts every heater, in hardware),
filtered by two RC poles and scaled to 0-0.553 V; a TLV9064 op-amp (on +5V_HEAT) drives an N-MOSFET's gate through
220 ohm so that the 1 ohm source resistor carries the set point as current (0-0.50 A); the drain pulls that current from
+5V_HEAT through five 1.5 ohm 2512 resistors (1.9 W at full current), which are the heater.  DroneChirp-ECP5
(2026-11-25): 0.50 A and 1.5 ohm, not the pod's 0.40 A and 2 ohm, so a group gives up to 2.5 W (the heater search's
prop-wash need; this board has its own heater buck, docs/LAYOUT.md "Thermal").  Linear, not switched: no heater edges
near the RF; the transistor's own heat (up to 0.74 W) lands in the zone too.  HEATn_I reads the source back.
References 5xx.

rp15 (2026-12-01, the coordinator on S6's headroom study): the pass device is the BUK98150-55A/CUF on the same land,
and the divider's 6.04 k is 6.81 k (0.553 A full scale at 3.3 V; the firmware caps each group at 0.50 A).

2026-11-27 (the coordinator's decision, docs/THERMAL.md 11): the BSP295 on the BCP56's SOT-223 footprint (G D S where it
had B C E) and U501 on +5V_HEAT, not +3V3.  The BCP56 at its hFE minimum, 25, needed 20-24 mA of base current through
100 ohm, more than the op-amp on 3.3 V could give; the MOSFET takes none, and at its highest threshold, cold, its gate
needs about 4.0 V for 0.60 A (3.8 V for 0.50 A), which the op-amp on +5V_HEAT gives.  220 ohm, not 100, keeps the
loop's phase margin where the BCP56's was (47 -> 57 deg at the op-amp's typical corner).  Each transistor needs about
10 x 10 mm of collector (drain) pour on B.Cu for its junction (the layout's).

DRONECHIRP_HEATER=1r2 (opt-in, 2026-11-27, docs/STACK_8LAYER_PLAN.md 3 item 17; the same name selects it in sim/ and
firmware/): five 1.2 ohm 2512s and the divider's 7.5 k, 0-0.60 A, up to 3.0 W a group (on 8 layers loops 1-2 reached
2.5 W in prop wash); the MOSFET then dissipates up to 0.89 W.  Unset or "1r5": the 1.5 ohm strings.  The source sense
is the 0.75 W 1206 in both.  Not for release (the coordinator, 2026-11-27).

The drawing (docs/SCHEMATIC_STYLE.md; redrawn 2026-12-01 after the pod's): the eight thermometers in a row along the
top, hanging from the sensors' I2C bus (two rails, entered once at the left edge); the TMP117s' ALERT outputs joined on
the THERM_N rail under them, with its pull-up to HEAT_ARM, which turns down the left side into every loop's gate; the
four loops below, each left to right from its set point to its heater.  Nothing on the sheet is joined by a net name.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, hpart, vpart, gnd, flag, W, J, label, note, title, box, series, down, up, hier, tap

GROUPS = [("1", "its sites and sensor from sim/thermal_layout.py (sim/THERMAL_LAYOUT.md)"),
          ("2", "its sites and sensor from sim/thermal_layout.py"),
          ("3", "its sites and sensor from sim/thermal_layout.py"),
          ("4", "its sites and sensor (U508) from sim/thermal_layout.py: the zone at 80 x 82 mm needs about 6.5 W in "
                "prop wash, more than three groups give")]

X_TH = 20.32                                   # THERM_N's rail down the left side, into every gate
Y_SDA, Y_SCL = 45.72, 50.8                     # the sensors' I2C bus: two rails above the row of thermometers
Y_CHIP = 81.28                                 # the row of thermometers
Y_TH = 104.14                                  # THERM_N's rail under the TMP117s
X_117 = [76.2 + 55.88 * k for k in range(4)]
X_1075 = [345.44 + 55.88 * k for k in range(4)]
X_GATE = 55.88                                 # each gate's pin 1
Y_LOOP = [149.86 + 62.23 * k for k in range(4)]


def loop(n, yc, unit, where, gate=None):
    """Heater loop n with its set-point row just above yc; the op-amp unit `unit` of U501; its gate U50(n+1), or
    `gate` (loop 4's is U509: U505-U508 are the TMP117s).  Left to right: the set point in (100 k to ground at the
    gate), the gate (THERM_N comes in from the rail at the left), the two-pole filter and divider, the amplifier, the
    MOSFET, the heater string up to +5V_HEAT; HEATn_I leaves at the right."""
    title(X_TH + 7.62, yc - 25, "Heater group %s: %s" % (n, where), size=1.6)
    ys = yc - G
    # the gate: HEATn_SET AND THERM_N
    g = U.part_at_pin("LVC1G08", gate or "U50%d" % (1 + int(n)), "1", X_GATE, ys, val_at=(X_GATE + 17.78, yc + 6.6))
    W((X_GATE - 15.24, ys), g.pin("1"))
    hier(X_GATE - 15.24, ys, "HEAT%s_SET" % n, "input", 180)
    # (netlist rp14, item 8) 100 k to ground on the set line, at the gate: with the pMCU blank, in reset or halted its
    # pin floats.  Fixed references after the sheet's own (R548-R551).  THERM_N's tap passes under it
    xp = X_GATE - 7.62
    J(xp, ys)
    down("R 100k", xp, ys, ref="R%d" % (547 + int(n)), text="left", fsize=1.27)
    ty = yc + 17.78
    bx, by = g.pin("2")
    W((bx, by), (bx - 2.54, by), (bx - 2.54, ty), (X_TH, ty))
    # (netlist rp15; the rules audit's finding 4) each gate's own 100 nF at its supply pin: the gates had none, and the
    # nearest capacitor on +3V3 stood 11-18 mm away.  Fixed references after the sheet's own (C534-C537)
    U.decouple(*g.pin("5"), ["C 100nF"], ["C%d" % (533 + int(n))], "+3V3", pitch=7.62, dy=5.08, fsize=1.27)
    gnd(*g.pin("3"))
    ox, oy = g.pin("4")
    # the filter: 16.9 k, 1 uF, 16.9 k, 1 uF || 6.81 k: 3.3 V of PWM -> 0.553 V (6.81 / 40.61; 1r2's 7.5 k: 0.599 V),
    # poles near 10 Hz
    a, b = series("R 16.9k", ox + 15.24, oy, fsize=1.27)
    W((ox, oy), a)
    n1 = b[0] + 12.7
    W(b, (n1, oy))
    J(n1, oy)
    down("C 1uF", n1, oy, text="right", fsize=1.27)
    a, b = series("R 16.9k", n1 + 20.32, oy, fsize=1.27)
    W((n1, oy), a)
    n2 = b[0] + 12.7
    W(b, (n2, oy))
    J(n2, oy)
    down("C 1uF", n2, oy, text="right", fsize=1.27)
    n3 = n2 + 25.4
    W((n2, oy), (n3, oy))
    J(n3, oy)
    down(ST["div"], n3, oy, text="right", fsize=1.27)
    xo = n3 + 45.72
    op = part("TLV9064", "U501", xo, yc, unit=unit, ref_at=(xo - 2.54, yc - 7.0), hide_value=True)
    px, py = op.pin({1: "3", 2: "5", 3: "10", 4: "12"}[unit])
    nx, ny = op.pin({1: "2", 2: "6", 3: "9", 4: "13"}[unit])
    qx, qy = op.pin({1: "1", 2: "7", 3: "8", 4: "14"}[unit])
    W((n3, oy), (px - 12.7, oy), (px - 12.7, py), (px, py))
    # the output: 220 ohm into the MOSFET's gate (2026-11-27; 100 ohm into the BCP56's base before; the BUK98150 from rp15)
    a, b = series("R 220 TF", qx + 17.78, qy, above=True, fsize=1.27)
    W((qx, qy), a)
    q = U.part_at_pin(FET, "Q50%d" % int(n), "1", b[0] + 12.7, qy, ref_at=(b[0] + 23.62, qy - 1.27), val_at=(b[0] + 23.62, qy))
    W(b, q.pin("1"))
    (cx, cy), (ex, ey) = q.pin("2"), q.pin("3")
    # compensation: 1 nF from the output to the inverting input, under the op-amp
    xt = qx + 2.54
    J(xt, qy)
    yk = qy + 8.89
    xl = nx - 3.81
    W((xt, qy), (xt, yk))
    a, b = series("C 1nF C0G", (xt + xl) / 2, yk, above=False, fsize=1.27)
    W((xt, yk), b)
    W(a, (xl, yk))
    W((nx, ny), (xl, ny), (xl, yk))
    J(xl, yk)
    # the source: the 1 ohm sense resistor down, the 1 k feedback back along a row below, HEATn_I out to the right
    yf = ey + 12.7
    W((ex, ey), (ex, yf))
    J(ex, yf)
    down("R 1 1206 0.75W", ex, yf, text="right", fsize=1.27)
    a, b = series("R 1k", (ex + xl) / 2, yf, above=False, fsize=1.27)
    W((ex, yf), b)
    W(a, (xl, yf), (xl, yk))
    # the drain: five 1.5 ohm (1r2: 1.2 ohm) 2512 in series up to +5V_HEAT
    yh = cy - 7.62
    W((cx, cy), (cx, yh))
    # (netlist rp15) the string's four inner nodes are named HEATn_S1..S4, so gen/project.py puts them in the Heater
    # class by one pattern (the rules audit: they were Net-(R5xx-Pad2), in Default)
    x = cx
    for k in range(5):
        a, b = series(ST["r"], x + 10.16, yh, fsize=1.27)
        W((x, yh), a)
        if k:
            label(x + 1.27, yh, "HEAT%s_S%d" % (n, k), size=0.9, justify="left top")
        x = b[0]
    W((x, yh), (x + 5.08, yh))
    flag("+5V_HEAT", x + 5.08, yh)                    # the heaters' own mux (power sheet)
    xout = x + 12.7
    W((ex, yf), (xout, yf))
    hier(xout, yf, "HEAT%s_I" % n, "output", 0)
    # what is on each node
    T = U.S.text
    T(ox + 1.0, oy + 3.6, "PWM, 3.3 V", size=1.0)
    T(n3 + 8.0, oy - 1.0, "0-%s V" % ST["fs"], size=1.0)
    T(ex + 14.0, yf - 1.0, "1 V/A: 0-%s V" % ST["fs"], size=1.0)
    T(cx + 5.0, yh + 5.6, "the heater: 5 x %s ohm 2512, 0-%s A, 0-%s W" % (ST["ohm"], ST["fs"], ST["p_str"]), size=1.0)
    return g, ty


def bus():
    """The sensors' I2C bus: SNS_SDA and SNS_SCL enter once, at the left edge, and run as two rails over the whole row
    of thermometers; each chip taps down from them.  The two pull-ups stand at the entry: 2.2 k since 2026-12-24
    (28 devices on about 230 mm of board, about 250 pF: 4.7 k gave a rise of about 1 us, the 100 kHz bus's limit)."""
    r_scl, r_sda = U.take("R R")                               # (R534 SCL, R535 SDA: the order they were first drawn in)
    x0 = 30.48
    W((x0, Y_SDA), (X_1075[-1] - 17.78, Y_SDA))
    W((x0, Y_SCL), (X_1075[-1] + X_A1, Y_SCL))                 # on past the last TMP1075: its A1 strap comes up to SCL
    hier(x0, Y_SDA, "SNS_SDA", "bidirectional", 180)
    hier(x0, Y_SCL, "SNS_SCL", "bidirectional", 180)
    up("R 2.2k", x0 + 10.16, Y_SDA, "+3V3", ref=r_sda, fsize=1.27)
    up("R 2.2k", x0 + 22.86, Y_SCL, "+3V3", ref=r_scl, rise=G + Y_SCL - Y_SDA, fsize=1.27)     # its wire crosses SDA's rail


def sensors():
    """The four TMP117s (the loops' own thermometers): on the bus, their ALERT outputs joined on THERM_N's rail."""
    title(X_117[0] - 7.62, 31.5, "Temperature: four TMP117 (+-0.1 C), one in each heater group, on the sensors' I2C bus", size=1.6)
    where = [("0x48", "GND", "loop 1's sensor"), ("0x49", "+3V3", "loop 2's sensor"),
             ("0x4A", "SNS_SDA", "loop 3's sensor"), ("0x4B", "SNS_SCL", "loop 4's sensor")]
    caps = U.take("C C C C")
    for k, (addr, add0, what) in enumerate(where):
        x = X_117[k]
        s = part("TMP117", "U5%02d" % (5 + k), x, Y_CHIP, val_at=(x + 2.54, Y_CHIP + 8.89))
        sda = tap(s.pin("6"), x - 15.24, Y_SDA)
        scl = tap(s.pin("1"), x - 20.32, Y_SCL)
        ax, ay = s.pin("4")
        if add0 == "GND":
            W((ax, ay), (ax - 2.54, ay))
            gnd(ax - 2.54, ay)
        elif add0 == "+3V3":
            W((ax, ay), (ax - 15.24, ay))
            flag("+3V3", ax - 15.24, ay)
        elif add0 == "SNS_SDA":                                # up to SDA's tap, where it turns into the pin
            W((ax, ay), (sda[0], ay), (sda[0], s.pin("6")[1]))
            J(sda[0], s.pin("6")[1])
        else:                                                  # up to SCL's tap
            W((ax, ay), (scl[0], ay), (scl[0], s.pin("1")[1]))
            J(scl[0], s.pin("1")[1])
        U.decouple(*s.pin("5"), ["C 100nF"], [caps[k]], "+3V3", pitch=7.62, dy=10.16)
        gnd(*s.pin("2"))
        tap(s.pin("3"), x + 15.24, Y_TH)                       # ALERT (open drain) down to THERM_N's rail
        U.S.text(x - 22.86, Y_CHIP + 18.0, "%s: %s (ADD0 to %s)" % (addr, what, add0.replace("SNS_", "")), size=1.27)
    # THERM_N: the rail under the four, its pull-up to HEAT_ARM, out to the pMCU on the right, and down the left side
    # to the gates
    r_th, = U.take("R")
    xe = X_117[-1] + 15.24
    W((X_TH, Y_TH), (xe, Y_TH), (xe + 15.24, Y_TH), (xe + 27.94, Y_TH))
    J(xe, Y_TH)
    arm(r_th, xe + 15.24)
    hier(xe + 27.94, Y_TH, "THERM_N", "output", 0)
    U.name(X_TH + 7.62, Y_TH, "THERM_N")


def arm(r_th, xa):
    """Netlist rp14, the heater arm line (the coordinator's item 8).  THERM_N's pull-up (R536, 2.2 k) is fed from
    HEAT_ARM, a pMCU pin (PA1), not from +3V3, and HEAT_ARM has 1 k to ground: with the pMCU blank, in reset or in its
    ROM bootloader the pin is high-impedance, THERM_N sits low and every gate holds its heater off, whatever the set
    lines do (the bootloader drives PA9, HEAT2_SET, high and pulls PA10, HEAT3_SET, up: AN2606 Table 108).  The
    values beat the bootloader's own pull-up on PB11 (THERM_N's pMCU pin; 25 k at least): 3.366 V x 3.2 k / 28.2 k =
    0.38 V, 0.46 V with the four gates' worst input leakage, against the gate's 0.8 V."""
    ya = Y_TH - 15.24
    t, b = vpart("R 2.2k", r_th, xa, Y_TH - G - 3.81, text="right", fsize=1.27)
    W(b, (xa, Y_TH))
    xr, xh = xa + 22.86, xa + 35.56
    W(t, (xa, ya), (xr, ya), (xh, ya))
    J(xr, ya)
    down("R 1k", xr, ya, ref="R552", text="right", fsize=1.27)
    hier(xh, ya, "HEAT_ARM", "input", 0)
    U.S.text(xa + 2.0, ya - 1.0, "from the pMCU (PA1)", size=1.0)


X_A1 = 30.48                                   # the column, right of a TMP1075, its A1 strap takes up to SCL's rail


def monitors():
    """Four more thermometers for telemetry, not control: TMP1075 (+-1 C max, 0.0625 C steps) at 0x4C-0x4E and 0x5F
    (A2 high; rp14 moved the fourth from 0x4F to free that address for the second level converter), on the same bus.
    They show the gradients the loops do not regulate: the cold end, each filter bank, the far end."""
    title(X_1075[0] - 22.86, 31.5, "Temperature telemetry: four TMP1075 (0x4C-0x4E, 0x5F) where the loops do not look", size=1.6)
    where = [("0x4C", ("GND", "GND"), "the cold end, by the regulators", "(outside the zone)"),
             ("0x4D", ("GND", "+3V3"), "channel A's filter bank", ""),
             ("0x4E", ("+3V3", "GND"), "channel B's filter bank", ""),
             # (netlist rp14) U513 was 0x4F (A1 high); its A1 on SCL makes it 0x5F (tmp1075.txt Table 7-2: 1 SCL 1)
             ("0x5F", ("SNS_SCL", "+3V3"), "the far end, by the jacks", "(outside the zone; A1 on SCL)")]
    for k, (addr, (a1, a0), what, more) in enumerate(where):
        x = X_1075[k]
        s = part("TMP1075", "U%d" % (510 + k), x, Y_CHIP, val_at=(x + 2.54, Y_CHIP + 7.62))
        tap(s.pin("1"), x - 17.78, Y_SDA)
        tap(s.pin("2"), x - 22.86, Y_SCL)
        U.S.nc(*s.pin("3"))
        # the address straps: the pins tied high meet one column up to a +3V3 flag, the pins tied low one column
        # down to a ground, and a pin on a bus line its own column up to that rail
        xh, xg = x + 20.32, x + 25.4
        straps = (("5", "+3V3"), ("6", a1), ("7", a0))
        hi = [s.pin(p) for p, net in straps if net == "+3V3"]
        lo = [s.pin(p) for p, net in straps if net == "GND"]
        ytop = s.pin("8")[1]
        W((xh, max(p[1] for p in hi)), (xh, ytop))
        flag("+3V3", xh, ytop)
        for p in hi:
            W(p, (xh, p[1]))
        for p in sorted(hi, key=lambda q: q[1])[1:-1]:
            J(xh, p[1])
        if lo:
            ybot = s.pin("4")[1] - 2.54
            W((xg, min(p[1] for p in lo)), (xg, ybot))
            gnd(xg, ybot)
            for p in lo:
                W(p, (xg, p[1]))
        for pnum, net in straps:
            if net == "SNS_SCL":
                tap(s.pin(pnum), x + X_A1, Y_SCL)
        U.decouple(*s.pin("8"), ["C 100nF"], ["C%d" % (530 + k)], "+3V3", pitch=7.62, dy=10.16)
        gnd(*s.pin("4"))
        U.S.text(x - 22.86, Y_CHIP + 18.0, "%s: %s" % (addr, what), size=1.27)
        if more:
            U.S.text(x - 22.86, Y_CHIP + 20.5, more, size=1.27)


def opamp_rest():
    """U501's power unit (its four amplifiers are the four loops)."""
    x, y = 533.4, 160.02                       # at the right end of loop 1's row, beside its notes
    p = part("TLV9064", "U501", x, y, unit=5, text="hide")
    U.decouple(*p.pin("4"), ["C 100nF"], [U.nref("C")], "+5V_HEAT", pitch=7.62)      # 2026-11-27: the gates need ~4 V
    gnd(*p.pin("11"))
    U.S.text(x - 25.4, y - 27.5, "U501, TLV9064: quad rail-to-rail op amp.", size=1.27)
    U.S.text(x - 25.4, y - 25.0, "Its supply, +5V_HEAT; units A-D are the", size=1.27)
    U.S.text(x - 25.4, y - 22.5, "four loops' amplifiers.", size=1.27)


# each loop's TLV9064 section (1 A, 2 B, 3 C, 4 D), by where the loop's lines go on the board (2026-11-25, approved:
# CLAUDE_CODE_CHAT.md Prompt 32): the op-amp lies with pins 1-7 (A, B) facing south, toward the feedback resistors,
# and 8-14 (C, D) north; A's output is pin 1 at the west end, B's pin 7 at the east end, C's pin 8 east, D's pin 14
# west.  Loop 1's transistor (Q501) is north-east: C.  Loop 2's (Q502) south-west: A.  Loop 3's (Q503) south-east: B.
# Loop 4's (Q504) west: D, as before.  Until 2026-11-25 loop n had section n, and loop 1's output and loop 3's ran
# round the chip.  Net names: HEATn_SET, HEATn_I and THERM_N are unchanged; only the unnamed Net-(U501x-...) move.
UNIT = {"1": 3, "2": 1, "3": 2, "4": 4}

# the heater strings (DRONECHIRP_HEATER, as sim/thermal.py reads it): the string's resistor, the divider's bottom
# resistor, the full scale, the string's power and the pass device's worst point at 5.0 V, I (5 V - I (R_string + 1 ohm))
# (netlist rp15, the coordinator's rule on S6's study, 2026-12-01: full scale = design x 3.3 / 3.0) the 1r5 divider
# 6.04 k -> 6.81 k: 0.553 A full scale at 3.3 V (6.81 / 40.61), 0.50 A down to +3V3 = 2.98 V; the firmware's
# HEATER_FS_MA_AT_3V3 is 553 and it caps each group at 0.50 A (FG2)
STRINGS = {"1r5": dict(r="R 1.5 2512", ohm="1.5", div="R 6.81k", div_k="6.81", fs="0.553", p_str="1.9",
                       q="0.74 W at 0.29 A"),
           "1r2": dict(r="R 1.2 2512", ohm="1.2", div="R 7.5k", div_k="7.5", fs="0.60", p_str="2.2",
                       q="0.89 W at 0.36 A")}
# the pass device (netlist rp15): the BUK98150-55A/CUF on the BSP295's land (gen/parts.py says why)
FET = "BUK98150"
HEATER_STRING = os.environ.get("DRONECHIRP_HEATER") or "1r5"
if HEATER_STRING not in STRINGS:
    raise SystemExit("DRONECHIRP_HEATER=%s: expected one of %s" % (HEATER_STRING, ", ".join(STRINGS)))
ST = STRINGS[HEATER_STRING]


def build(S):
    U.begin(S, ref_base=500)
    title(20, 18, "Heaters and sensors: the regulated zone's four loops and eight thermometers", size=3.0)
    # (the order of these calls is the order the references were first numbered in: loops 1-3, the TMP117s and the
    # pulls, U501's supply, loop 4, the TMP1075s.  Keep it; where each lands on the sheet is free)
    gates = [loop(n, Y_LOOP[k], UNIT[n], where) for k, (n, where) in enumerate(GROUPS[:3])]    # (gate, THERM_N's row)
    bus()
    sensors()
    opamp_rest()
    gates.append(loop("4", Y_LOOP[3], UNIT["4"], GROUPS[3][1], gate="U509"))      # drawn last: no earlier reference moves
    monitors()
    # THERM_N's rail down the left: from under the TMP117s to the last gate
    rows = [ty for g, ty in gates]
    W((X_TH, Y_TH), (X_TH, rows[-1]))
    for y in rows[:-1]:
        J(X_TH, y)
    xn = 393.7                                 # the notes: a column beside the loops, each beside the loop row it is read with
    note(xn, Y_LOOP[0] - 14, "The loop, left to right.  74LVC1G08 AND gate: the pMCU's PWM (HEATn_SET) passes only while THERM_N is "
         "high.  Two RC poles near 10 Hz and the %s k divider turn 3.3 V of PWM into a 0-%s V set point.  One section "
         "of the TLV9064 (on +5V_HEAT) drives a BUK98150-55A N-MOSFET's gate through 220 ohm so that the 1 ohm source "
         "resistor sits at the set point: 0-%s A, which the drain pulls from +5V_HEAT through five %s ohm 2512 "
         "resistors.  Those are the heater: 0-%s W a group.  Linear, not switched: no heater edges near the RF.  "
         "1 nF and 1 k close the loop round the op amp." % (ST["div_k"], ST["fs"], ST["fs"], ST["ohm"], ST["p_str"]),
         cols=84, size=1.27)
    note(xn, Y_LOOP[1] - 14, "Each loop holds HEATn_I (V across 1 ohm) at its set point.  The pMCU closes the temperature loop "
         "(65 C, firmware/heater.c) by moving the set points; HEATER_MAX_MW caps the sum (9 W, firmware/src/config.h: "
         "the four groups' prop-wash need with margin, docs/LAYOUT.md; at most 2.0 A of +5V_HEAT in all at 4.5 V, the "
         "heaters' own buck and mux, docs/POWER_BUDGET.md).  The MOSFET dissipates up to %s (its drain pour is "
         "heater area too).  With the gate's output low the %s k holds the set point at 0 V and the heater is off."
         % (ST["q"], ST["div_k"]), cols=84, size=1.27)
    note(xn, Y_LOOP[2] - 14, "Off without firmware.  100 k holds each set line low at its gate while the pMCU's pin floats.  The "
         "pMCU's ROM bootloader drives PA9 (HEAT2_SET) high and pulls PA10 (HEAT3_SET) up (AN2606 Table 108), so the "
         "set lines are not the protection: the arm line is.  THERM_N's 2.2 k pull-up comes from HEAT_ARM (the "
         "pMCU's PA1, 1 k to ground): blank, in reset or in the bootloader the pin is high-impedance, THERM_N is "
         "low and every gate is shut.  The firmware raises HEAT_ARM once it runs and has checked each TMP117's "
         "limits (therm mode, 85 C / 80 C, kept in their EEPROM).  Armed, any sensor over 85 C pulls THERM_N low "
         "and cuts every heater at the gates, with no firmware involved.  The pMCU reads THERM_N too.", cols=84, size=1.27)
    note(xn, Y_LOOP[3] - 14, "THERM_N low also takes +5V_HEAT away (rp16, the power sheet): U1314 inverts it onto the heaters' "
         "TPS2121 mux's OV1 and OV2, so both of its inputs turn off and the strings have no supply at all.  A shorted pass "
         "device then cannot run on: the 85 C parts settle at 77-80 C on the TMP117s' 85 / 80 C limits (thermal agent T2, "
         "docs/THERMAL.md section 15).  While the pMCU is blank or disarmed, THERM_N is low and the supply is off.",
         cols=84, size=1.27)
