"""Rev B's GNSS strip and samplers by hand, in one place for the placement (gen/placement.revb_parts puts the parts
where this says) and the copper (gen/routes.revb_copper lays the lines, vias and In2 crossings this says).  No
imports: KiCad's own Python reads it (CLAUDE_PCB.md section 36).

Board millimetres (gen/outline.py's frame).  A part is given by where each of its pads goes, keyed by the pad's net
(the net's last path component, e.g. "G0_S0"); gen/placement turns that into a position and rotation and checks the
part's nets against it, so a renumbered schematic cannot put a part at another part's place.

The front end (docs/gnss_timing/FRONTEND.md; outline.FRAMES): each lane's chain runs SAW -> 8.2 nH -> LNA twice in its
input can and twice in its output can.  Every stage is laid the same way in a frame of its own (a, b): the LNA at the
origin, the signal flowing +a, the LNA's supply side +b.  In that frame the BGA524N6 sits as KiCad's rot 180 has it
(AI on the -a side at b 0, AO at (+0.2, -0.4), VCC (+0.2, 0), PON (-0.2, +0.4), ground at (+0.2, +0.4) and (-0.2, -0.4))
and the SAW as rot 0 has it (IN at -a, OUT at (+0.4, -0.25), ground at (0, +-0.25) and (+0.4, +0.25)).  The board
frame of a stage is that one, or that one turned 180 degrees about the LNA (an LNA at rot 0):

    the 8.2 nH stands upright between SAW and LNA (1.4-1.8 mm between their courtyards: an 0402 lying in line needs
      1.9); the SAW's OUT runs to its lower pad, its upper pad to AI along AI's own axis;
    AO leaves along -b's side, runs 1.2 mm along a, then rises to the next SAW's IN;
    VCC leaves +a, turns to +b; PON goes straight to +b; they meet on a supply rail at b 1.75 that runs back over the
      stage to the ferrite (upright, a -3.2), with the 10 pF and the 100 nF hanging from it, each with its own ground via;
    each LNA ground pin has its own via; the SAW's three ground pads are tied together and go down two vias on -b.

The chain leaves a can only on In2, under the ring (docs/REVB.md): into the input can from the U.FL, from the input can
into the output can through the 10 dB pad, and out of the output can to the sampler's D.  Each crossing has a ground
via beside each of its signal vias.
"""
W = 0.25          # the chain's line in the cans (the LNA's pads are 0.25, the SAW's 0.2 wide)
W_RF = 0.29       # 50 ohm (sim/rf_lines.RF_W) on F.Cu: the GNSS jack's line
W_RF_IN2 = 0.22   # DroneChirp-ECP5 (JLC06161H-7628, 2026-11-25): 50 ohm on In2, 0.4 mm below In1 and 0.2028 mm above In3's
#                   ground fill (IPC-2141 asymmetric stripline, er 4.4; the board agent).  The pod's 0.29 used B.Cu at 0.21 mm
#                   as the lower reference and comes out at 41-45 ohm in this stack.  Every RF segment laid on In2 here
W_SUP = 0.2       # an LNA's supply
W_GND = 0.25      # a ground pad to its via
W_CLK = 0.2       # the sampler clocks' legs (the ADCLK944's and NB7V52M's pins are 0.25 wide at 0.5 mm pitch)

# each lane's stages: (SAW, inductor, LNA, the LNA's supply suffix); can 0 holds stages 0 and 1, can 1 stages 2 and 3
STAGES = [("FL%d01", "L%d01", "U%d02", 0), ("FL%d02", "L%d02", "U%d03", 1),
          ("FL%d03", "L%d03", "U%d04", 2), ("FL%d04", "L%d04", "U%d05", 3)]
# the LNAs' rotation: AI must face its SAW (rev B's first anchors had every LNA turned the other way, AI away from
# the SAW feeding it and AO away from the next one: no chain could be laid)
LNA_ROT = {(0, 0): 0, (0, 1): 180, (1, 0): 180, (1, 1): 0}
SAW_ROT = {(0, 0): 180, (0, 1): 0, (1, 0): 0, (1, 1): 180}
# Where each lane's chain enters its input can: "inner" (the pod's: from the U.FL above the can's inner end, flowing out
# toward the edge, crossing into the output can at the outer end) or "outer" (DroneChirp-ECP5, Prompt 45: from an edge
# SMA, ~14 mm from the edge to the first SAW).  Outer turns the input can's four stages end for end: the same places
# mirrored about the can's centre (INPUT_X), each chip turned 180 degrees (so its stage frame flows the other way and its
# supply rail lies on the other side of the chain, as the output can's do); the crossing into the output can then leaves
# LNA2's AO at the inner end and runs on In2 along the 1 mm gap between the cans to the output can's outer end, where the
# 10 dB pad has always been.  The output can, its exit and the sampler's feed do not change.
ENTRY = {0: "outer", 1: "outer"}
INPUT_X = {"FL%d01": 33.0, "U%d02": 29.8, "FL%d02": 26.4, "U%d03": 23.2}   # lane 0's input can, inner entry
CAN_XC = 28.0                                                            # lane 0's cans' centre line


def input_x(lane, ref_pat):
    """Lane 0's x of an input-can chip (FL%d01 .. U%d03) for this lane's entry (gen/placement mirrors it for lane 1)."""
    x = INPUT_X[ref_pat]
    return 2 * CAN_XC - x if ENTRY[lane] == "outer" else x


for _k in list(LNA_ROT):
    if _k[1] == 0 and ENTRY[_k[0]] == "outer":
        LNA_ROT[_k] = (LNA_ROT[_k] + 180) % 360
        SAW_ROT[_k] = (SAW_ROT[_k] + 180) % 360


def mx(p, lane):
    """Lane 1 is lane 0 mirrored about the board's centre line, where the lanes are mirror images (outside the cans)."""
    return p if lane == 0 else (80.0 - p[0], p[1])


def pr(p, lane, yc):
    """... and turned 180 degrees about (40, yc) inside a can (its chips are lane 0's turned 180 degrees)."""
    return p if lane == 0 else (80.0 - p[0], 2 * yc - p[1])


def stage(lane, k, saw_xy, lna_xy, next_saw_xy):
    """One stage's parts and copper in board mm.  Returns (parts, copper): parts {role: {net: (x, y)}}, copper a list
    of ("track", net, layer, [points], width) and ("via", net, (x, y))."""
    lx, ly = lna_xy
    can = 0 if k < 2 else 1
    s = 1.0 if LNA_ROT[(lane, can)] == 180 else -1.0

    def P(a, b):
        return (lx + s * a, ly + s * b)
    a_s = s * (saw_xy[0] - lx)                     # the SAW's centre in the stage's frame (negative)
    a_m = (a_s + 0.2) / 2                          # the inductor: midway between the SAW's courtyard (+0.8) and the LNA's (-0.6)
    g = "G%d_" % lane
    S, A, V, O = g + "S%d" % k, g + "A%d" % k, g + "V%d" % k, g + "O%d" % k
    parts = {
        "L": {S: P(a_m, -0.48), A: P(a_m, 0.48)},
        "C10": {V: P(-0.9, 1.75), "GND": P(-0.9, 2.71)},
        "C100": {V: P(-1.9, 1.75), "GND": P(-1.9, 2.71)},
        "FB": {V: P(-3.2, 1.5125), "+2V8_GNSS": P(-3.2, 3.0875)},
    }
    cu = []

    def t(net, pts, w, layer=0):
        cu.append(("track", net, layer, pts, w))

    def v(net, p):
        cu.append(("via", net, p))
    # the signal: SAW OUT -> the inductor's lower pad; its upper pad -> AI along AI's axis
    t(S, [P(a_s + 0.4, -0.25), P(a_m, -0.48)], W)
    t(A, [P(a_m, 0.48), P(-0.75, 0.0), P(-0.2, 0.0)], W)
    # the LNA's grounds, a via each
    t("GND", [P(-0.2, -0.4), P(-0.4, -1.05)], W_GND); v("GND", P(-0.4, -1.05))
    t("GND", [P(0.2, 0.4), P(0.35, 1.1)], W_GND); v("GND", P(0.35, 1.1))
    # the supply: VCC out along +a and up, PON straight up, the rail back over the stage to the ferrite
    t(V, [P(0.2, 0.0), P(0.95, 0.0), P(0.95, 1.75), P(-3.2, 1.75)], W_SUP)
    t(V, [P(-0.2, 0.4), P(-0.2, 1.75)], W_SUP)
    for a in (-0.9, -1.9):
        t("GND", [P(a, 2.71), P(a, 3.35)], W_GND); v("GND", P(a, 3.35))
    t("+2V8_GNSS", [P(-3.2, 3.0875), P(-3.2, 3.85)], W_SUP); v("+2V8_GNSS", P(-3.2, 3.85))
    # the SAW's grounds: the three pads tied, two vias on the -b side
    t("GND", [P(a_s + 0.4, 0.25), P(a_s, 0.25), P(a_s, -0.25), P(a_s, -0.95), P(a_s - 0.7, -0.95)], 0.2)
    v("GND", P(a_s, -0.95)); v("GND", P(a_s - 0.7, -0.95))
    # AO -> the next SAW's IN, in the same can
    if next_saw_xy is not None:
        d = s * (next_saw_xy[0] - lx)
        t(O, [P(0.2, -0.4), P(1.4, -0.4), P(d - 0.8, 0.0), P(d - 0.4, 0.0)], W)
    return parts, cu


def front_end(lane, chips):
    """A lane's whole front end from its chips' positions (chips: ref -> (x, y), the anchors of
    gen/placement._gnss_anchors).  Returns (parts {role: {net: (x, y)}}, copper)."""
    h = 7 + lane
    g = "G%d_" % lane
    parts, cu = {}, []

    def t(net, pts, w, layer=0):
        cu.append(("track", net, layer, pts, w))

    def v(net, p):
        cu.append(("via", net, p))
    for k, (saw, ind, lna, _) in enumerate(STAGES):
        nxt = chips[STAGES[k + 1][0] % h] if k in (0, 2) else None
        p, c = stage(lane, k, chips[saw % h], chips[lna % h], nxt)
        for role, pads in p.items():
            parts["%s%d" % ({"C10": "CA", "C100": "CB"}.get(role, role), k)] = pads
        cu += c
    yc0 = chips["FL%d01" % h][1]
    yc1 = chips["FL%d03" % h][1]
    J, N1 = g + "JACK", g + "N1"
    # ---- the input (DroneChirp-ECP5, Prompt 45: an edge SMA, not a U.FL): the jack on the board's edge beside the input
    # can's outer top corner (JACK_XY), its ESD diode and 33 pF at the jack, then 50 ohm on F.Cu along the strip between
    # the cold slot and the can's top ring (y 28.8, where the U.FL's line ran) to the In2 crossing at the can's inner end.
    # The chain keeps its order (in at the inner end, out at the inner end to the sampler): turned the other way it would
    # start 14 mm from the edge, not 30, but the input can's stages, the crossing between the cans and the output can's
    # exit would all be redrawn, and the output's 13 mm back to the sampler added.  The line passes the lane bridge's TX
    # pair, which the router takes under it on In2.
    jx, jy = mx(JACK_XY[lane], lane)                                   # in lane 0's frame (x from the left edge)
    jack = mx((jx, jy), lane)
    parts["D_IN"] = {J: mx((jx + 4.6, jy), lane), "GND": mx((jx + 4.6, jy + 0.96), lane)}   # just past the jack's legs
    parts["C_IN"] = {J: mx((jx + 5.78, jy), lane), N1: mx((jx + 6.74, jy), lane)}
    t(J, [jack, mx((jx + 5.78, jy), lane)], W_RF)
    t("GND", [mx((jx + 4.6, jy + 0.96), lane), mx((jx + 4.6, jy + 1.6), lane)], W_GND); v("GND", mx((jx + 4.6, jy + 1.6), lane))
    saw0 = chips["FL%d01" % h]
    if ENTRY[lane] == "outer":
        # F.Cu from the 33 pF to a via outside the can's outer wall (WALL_Y: lane 1's jack is lower), In2 under the wall
        # to a via inside, left of the first SAW's IN, and its IN pad (each via with a ground via beside it)
        yw = WALL_Y[lane]
        x0 = jx + 7.3
        if abs(jy - yw) <= OUTER_VIA_X - 0.3 - x0:
            way = [(x0, jy), (x0 + abs(jy - yw), yw)]
        else:                                          # down (lane 1: up) beside the can, then in
            sg = 1.0 if yw > jy else -1.0
            way = [(x0, jy), (x0 + 3.1, jy + sg * 3.1), (x0 + 3.1, yw - sg * 1.8), (x0 + 4.9, yw)]
        t(N1, [mx(p, lane) for p in [(jx + 6.74, jy)] + way + [(OUTER_VIA_X, yw)]], W_RF)
        ov, iv = mx((OUTER_VIA_X, yw), lane), pr((INNER_VIA_X, yc0), lane, yc0)
        v(N1, ov); v("GND", mx((OUTER_VIA_X, yw + 0.85), lane))
        t(N1, [ov, iv], W_RF_IN2, layer=1)
        v(N1, iv); v("GND", pr((INNER_VIA_X, yc0 + 0.85), lane, yc0))
        t(N1, [iv, (saw0[0] + (-0.4 if lane == 0 else 0.4), saw0[1])], W)
    else:
        # up to the strip at 45 degrees, then along it: lane 1's jack sits lower (below loop 1's TMP117 U505 and the heater
        # R508 under the corner: neither moves, both sited by sim/thermal_layout.py), so its line first runs up beside the
        # can's ring, 2.0 mm off it, crossing TX1's way down from its bridge (the router takes TX1 under it on In2)
        up = [(jx + 7.3, jy)] if jy - 28.8 < 4.0 else [(jx + 7.3, jy), (jx + 10.3, jy - 3.0), (jx + 10.3, 30.0)]
        t(N1, [mx(p, lane) for p in [(jx + 6.74, jy)] + up + [(up[-1][0] + up[-1][1] - 28.8, 28.8), (31.75, 28.8)]], W_RF)
        v(N1, mx((31.75, 28.8), lane)); v("GND", mx((31.75, 29.65), lane))
        t(N1, [mx((31.75, 28.8), lane), mx((34.35, 31.4), lane), mx((34.35, 35.8), lane)], W_RF_IN2, layer=1)
        v(N1, mx((34.35, 35.8), lane)); v("GND", mx((34.35, 36.65), lane))
        t(N1, [mx((34.35, 35.8), lane), (saw0[0] + (0.4 if lane == 0 else -0.4), saw0[1])], W)
    # ---- the input can to the output can: LNA2's AO down to In2, under both rings, up into the 10 dB pad ----
    O1, Pn = g + "O1", g + "P"
    lna2 = chips["U%d03" % h]
    if ENTRY[lane] == "outer":
        # LNA2 stands at the inner end: AO out toward the inner wall (over its own VCC's first run, 0.4 mm off), a via
        # inside the input can, then In2 down the can's inner end, along the gap between the cans and down into the
        # output can at its outer end, to the via the pod's crossing always ended on (vb)
        ao = pr((lna2[0] + 0.2 if lane == 0 else 80.0 - lna2[0] + 0.2, yc0 - 0.4), lane, yc0)
        va = pr((INTERCAN_X, yc0 - 0.4), lane, yc0)
        t(O1, [ao, va], W)
        v(O1, va); v("GND", (va[0], va[1] - 0.85))      # above it in both lanes (In2 leaves it downward)
        vb = mx((22.3, 43.45), lane)
        t(O1, [va, mx((INTERCAN_X, GAP_Y), lane), mx((22.3, GAP_Y), lane), vb], W_RF_IN2, layer=1)
        v(O1, vb); v("GND", mx((21.45, 43.45), lane) if lane == 0 else (58.55, 43.45))
    elif lane == 0:
        ao = (lna2[0] - 0.2, lna2[1] + 0.4)                              # AO, rot 0
        va = (22.3, 39.75)
        t(O1, [ao, (22.3, ao[1]), va], W)
        sa = (21.45, 39.75)
    else:
        ao = (lna2[0] + 0.2, lna2[1] - 0.4)                              # AO, rot 180: on top, the supply below it
        va = (58.4, 39.75)
        t(O1, [ao, (58.4, ao[1]), va], W)
        sa = (57.55, 39.6)
    if ENTRY[lane] != "outer":
        vb = mx((22.3, 43.45), lane)
        v(O1, va); v("GND", sa)
        t(O1, [va, vb], W_RF_IN2, layer=1)
        v(O1, vb); v("GND", mx((21.45, 43.45), lane) if lane == 0 else (58.55, 43.45))
    # (the shunt R_P1 lies 0.7 mm below the ring's parts keep-out, gen/placement.KEEPOUTS)
    parts["R_P1"] = {O1: mx((22.3, 44.15), lane), "GND": mx((23.32, 44.15), lane)}
    parts["R_P2"] = {O1: mx((22.3, 45.08), lane), Pn: mx((22.3, 46.1), lane)}
    parts["R_P3"] = {Pn: mx((22.3, 47.4), lane), "GND": mx((22.3, 48.42), lane)}
    saw2 = chips["FL%d03" % h]
    t(O1, [vb, mx((22.3, 45.08), lane)], W)
    t(Pn, [mx((22.3, 46.1), lane), mx((22.3, 47.4), lane), (saw2[0] + (-0.4 if lane == 0 else 0.4), saw2[1])], W)
    t("GND", [mx((23.32, 44.15), lane), mx((23.95, 43.5), lane)], W_GND); v("GND", mx((23.95, 43.5), lane))
    t("GND", [mx((22.3, 48.42), lane), mx((22.3, 49.1), lane)], W_GND); v("GND", mx((22.3, 49.1), lane))
    # ---- out of the output can: LNA4's AO up to the 33 pF, up to In2 at the can's corner (lane 1: turned) ----
    O3, D = g + "O3", g + "D"
    lna4 = chips["U%d05" % h]
    ao4 = (lna4[0] + 0.2, lna4[1] - 0.4) if lane == 0 else (lna4[0] - 0.2, lna4[1] + 0.4)
    parts["C_OUT"] = {O3: pr((33.8, 45.48), lane, yc1), D: pr((33.8, 44.52), lane, yc1)}
    t(O3, [ao4, pr((33.8, 45.48), lane, yc1)], W)
    exit_ = pr((33.8, 43.6), lane, yc1)
    t(D, [pr((33.8, 44.52), lane, yc1), exit_], W)
    v(D, exit_); v("GND", (34.6, 43.25) if lane == 0 else (47.0, 51.4))
    return parts, cu, exit_


# ---- the samplers and their clocks --------------------------------------------------------------------------------
# The ADCLK944 (U103, rot 90 at (40, 64.5)) drives four outputs: Q0 on its left (flip-flop A, far left), Q1 at its top
# left (sampler 0), Q2 at its top right (flip-flop B, far right), Q3 on its right (sampler 1).  Each sampler now faces
# its own output with its CLK pins down: U710 at rot 0 above-left of the fanout, U810 at rot 0 above-right of it (the
# reference buffer moved 2 mm right to let Q3 by); D to the left, fed from In2, Q to the right, to the RX mux.
# Q1 and Q3 are laid on the top layer by plan, each
# leg's 100 ohm pull-down at the driver's end and its 100 pF block at the sampler's end.  Q0 and Q2 cannot reach their
# flip-flops on the top layer (Q0 would cross flip-flop A's D input or its legs; Q2 sampler 1's clock): their pull-downs
# stand at the pins, then each leg drops to In2 (rev A's Q0 did), which the router finishes.
# A pull-down's signal pad on a leg 0.5 mm from the other leg is set 0.27 mm off its leg's centre line, away from the
# other: centred on it, the pad came 0.13 mm from the other leg.
SAMPLER = {0: (34.6, 57.0, 0), 1: (47.0, 58.6, 0)}
# DroneChirp-ECP5 (Prompt 45): each lane's GNSS input is an edge SMA (BWSMA-KWE-Z001, as the far end's), lane 0 on the
# left edge, lane 1 on the right: its centre pin 7.0 mm in, as the far end's are from theirs (the barrel 4.6 mm past the
# edge); lane 0's 32.0 mm down, so its leg pads (2.2 mm, 2.55 mm from the pin) clear the cold slot's milling (y 27) by
# 0.8 mm, the heater R547 under it and the TMP117 U508 at (3, 42); the M3 holes at (3.5, 6.5) and (76.5, 6.5) are 25 mm
# off.  Both stand inside the regulated zone, beside their input cans (Prompt 45): their cables carry heat out of it,
# which sim/thermal_layout.py does not model yet (the far end's jacks stand beyond the SMA slot for that reason)
JACK_XY = {0: (7.0, 32.0), 1: (73.0, 47.5)}
# outer entry (ENTRY), in lane 0's frame: the outer-wall via just outside the input can's outer wall (x 20.5; its clip at
# (20.5, 35.8)), the inside via 0.85 mm left of the first SAW's IN, each lane's wall crossing height (lane 1's lower, its
# jack being lower), the inter-can crossing's via inside the inner wall and its run along the gap between the cans
OUTER_VIA_X, INNER_VIA_X, WALL_Y = 19.2, 21.75, {0: 35.8, 1: 38.6}
INTERCAN_X, GAP_Y = 34.25, 41.6    # lane 1's 15.5 mm lower: U505 and the heater R508's courtyard come to
#                                                 0.1 mm of its legs from y 31 to 47
MUX = {0: (40.6, 54.6, 270), 1: (54.5, 58.4, 270)}
U901_AT = (40.0, 46.4, 0)          # 2 mm up the corridor (2026-11-24): the RX mux's A0 pins need a way up under it


def clocks(pin):
    """The planned clock legs, their parts and the sampler's D feeds' ends.  pin(ref, num) -> (x, y) of a placed pad.
    Returns (parts, copper)."""
    parts, cu = {}, []

    def t(net, pts, w, layer=0):
        cu.append(("track", net, layer, pts, w))

    def v(net, p):
        cu.append(("via", net, p))
    # DroneChirp-ECP5: Q1 feeds the second fan-out stage (U1401, the telemetry sheet) and Q3 is the monitor output (the
    # 5 GHz detector, the CLK TP); the samplers' clocks come from U1401, which stands right above the fan-out
    # (gen/placement.py: U103 2.2 mm lower than the pod had it).  Q1 (CLK_FO2) goes up and left round U1401 into its
    # CLK pins, routed; its 100 ohm pull-downs stand on the bottom by the pins (no room between the two chips' pin rows).
    # Q3 keeps the pod's sampler-1 leg start: a pull-down on each leg at the driver.
    p_q, n_q = pin("U103", "7"), pin("U103", "6")
    yP = p_q[1] - 0.65
    xs = p_q[0] + 1.44
    parts["R117"] = {"CLK_MON_P": (xs + 0.65, yP), "GND": (xs + 0.65, yP - 1.02)}
    parts["R118"] = {"CLK_MON_N": (n_q[0] + 1.54, n_q[1] + 0.27), "GND": (n_q[0] + 1.54, n_q[1] + 1.29)}
    t("CLK_MON_P", [p_q, (xs, p_q[1]), (xs + 0.65, yP)], W_CLK)
    # (tap helper, 2026-11-26) the detector's tap pad to pad: R117.1 -> C1433.1 along the pull-down's row, C1433.2 down
    # into R1429.1 (gen/placement.ecp5_rf_parts stands them so: 0.34 mm of track each; S2d's l1, l2)
    t("CLK_MON_P", [(xs + 0.65, yP), (xs + 0.65 + 0.94, yP)], W_CLK)
    t("DCLK_AC", [(xs + 0.65 + 1.90, yP), (xs + 0.65 + 1.90, yP + 0.92)], W_CLK)
    # (tap helper, 2026-11-26) R1429.2 (DCLK_T) to the bottom: walled in on the top in gate tap1b (CLK_MON_N's, DCLK_AC's
    # and DLY_OUT_P's pads); its via 0.66 mm below lands on R1430.1 (DCLK_T, bottom), the router joins C1434.1 there
    x29, y29 = xs + 0.65 + 1.90, yP + 0.92 + 1.02
    t("DCLK_T", [(x29, y29), (x29 + 0.05, y29 + 0.66)], W_CLK); v("DCLK_T", (x29 + 0.05, y29 + 0.66))
    t("CLK_MON_N", [n_q, (n_q[0] + 1.54, n_q[1]), (n_q[0] + 1.54, n_q[1] + 0.27)], W_CLK)
    t("GND", [(xs + 0.65, yP - 1.02), (xs + 0.65, yP - 1.7)], W_GND); v("GND", (xs + 0.65, yP - 1.7))
    t("GND", [(n_q[0] + 1.54, n_q[1] + 1.29), (n_q[0] + 1.54, n_q[1] + 1.97)], W_GND); v("GND", (n_q[0] + 1.54, n_q[1] + 1.97))
    # Q2's start (DroneChirp-ECP5): U1401 now stands over the fan-out's top pins, so Q2 can no longer rise to In2 between
    # the samplers.  Each leg goes up into the 1.05 mm between the two chips' pin rows and right, P above N (no crossing),
    # to its own via clear of U1401's corner; In2 from there to flip-flop B as before (routes.IN2_FIRST).  Their 100 ohm
    # pull-downs stand on the bottom right under the vias (gen/placement.ecp5_rf_parts), each a short B.Cu stub off its
    # via, its ground pad on B.Cu's fill.
    # (RF corner helper, 2026-11-26: PARITY P26 and S3's return-via rule) the legs and vias moved so both supply pins at
    # the corner get a via at the pin (U1401.8 east of its pin, U103.8 past its tip or above it) and both Q2 vias a ground
    # via within 1 mm: P's lane 0.11 mm lower (64.35), N's on the pin tips' line (64.84, U103's pin 9 its own); the vias
    # 0.45 and 0.15 mm further east (P 42.40, N 42.95); the In2 pair north at x 42.40 / 42.90, 0.5 mm east of U1401.8's
    # corner via, with CLK_SM_N's via 0.2 mm east (clock_vias) to keep N's run 0.27 mm clear of it; one ground via south of
    # N's lane (Q2_GND: 0.99 mm from P's via, 0.67 from N's).  The old vias stood at (41.95, 64.25) / (42.80, 64.75) with
    # the In2 pair at 41.95 / 42.60: no via for U1401.8 or U103.8 and no ground via for Q2 (place_rf's reports).  The
    # pull-downs R113/R114 stand beside the vias on B.Cu stubs (clock_vias "AT", gen/placement.ecp5_rf_parts).
    vv0 = clock_vias(pin)
    p_q, n_q = pin("U103", "10"), pin("U103", "9")
    vq, vn = vv0["Q2"], vv0["Q2_N"]
    t("Net-(U103-Q2)", [p_q, (p_q[0], vq[1]), vq], W_CLK); v("Net-(U103-Q2)", vq)
    t("Net-(U103-Q2_N)", [n_q, (n_q[0], vn[1]), vn], W_CLK); v("Net-(U103-Q2_N)", vn)
    v("GND", vv0["Q2_GND"])
    # (2026-11-25) and its first stretch of In2: north from the vias past U1401's right side, then east over the monitor
    # clock's two vias (CLK_SM, below), so Q2 (routed first, IN2_FIRST) does not take the short way east under them and
    # shut the monitor clock's run south off; the router goes on from x 45 to flip-flop B
    yq = pin("U1401", "12")[1] - 0.85                       # 0.85 mm above U1401's Q1 pin: clear of CLK_SM's vias
    xq = vq[0] + 0.5
    t("Net-(U103-Q2)", [vq, (vq[0], yq), (45.0, yq)], W_RF_IN2, layer=1)
    t("Net-(U103-Q2_N)", [vn, (xq, vn[1] - abs(vn[0] - xq)), (xq, yq + 0.5), (45.0, yq + 0.5)], W_RF_IN2, layer=1)
    # Q0's start: out to the left along the pins' axis, a pull-down on each leg, each leg to its own via
    p_q, n_q = pin("U103", "15"), pin("U103", "14")          # Q0 (38.54, 64.75), Q0_N (38.54, 64.25)
    parts["R112"] = {"Net-(U103-Q0_N)": (36.3, n_q[1] - 0.27), "GND": (36.3, n_q[1] - 1.29)}
    parts["R111"] = {"Net-(U103-Q0)": (37.3, p_q[1] + 0.27), "GND": (37.3, p_q[1] + 1.29)}
    t("Net-(U103-Q0_N)", [n_q, (35.2, n_q[1])], W_CLK); v("Net-(U103-Q0_N)", (35.2, n_q[1]))
    t("Net-(U103-Q0)", [p_q, (36.6, p_q[1]), (36.2, p_q[1] + 0.45)], W_CLK); v("Net-(U103-Q0)", (36.2, p_q[1] + 0.45))
    t("GND", [(36.3, n_q[1] - 1.29), (35.6, n_q[1] - 1.29)], W_GND); v("GND", (35.6, n_q[1] - 1.29))
    t("GND", [(37.3, p_q[1] + 1.29), (37.3, p_q[1] + 1.97)], W_GND); v("GND", (37.3, p_q[1] + 1.97))
    # ---- DroneChirp-ECP5 (2026-11-25): the legs the router found walled in at a pin even with nothing else routed, and
    # the monitor sampler's ends (U1403 moved out of the clock corner, below).  The pull-downs and blocks on the bottom
    # stand at the vias clock_vias() gives (gen/placement.ecp5_rf_parts lays them)
    vv = clock_vias(pin)
    for ref, (net, via, pad, _, _) in vv["AT"].items():      # each bottom pull-down's (and C125's) stub off its via
        t(net, [via, pad], W_CLK, layer=2)
    # (1) the second stage's input, U103 Q1 -> U1401's CLK pins (CLK_FO2): both legs up into the band between U103's top
    # pin tips and U1401's bottom ones (0.95 mm: two 0.2 mm lanes, 0.18 mm apart) and left, P (pin 12, the outer one) on
    # the lower lane, N on the upper: P wraps round N, up the outer column into C1405 and U1401's top CLK pin, N up the
    # inner one into C1406 and CLK_N.  The router's P line, straight from pin 12 toward C1405, ran through C1406's pad,
    # and its P via beside pin 11 walled N in (U103.11 in every route).  The blocks stand where they stood.
    p12, p11 = pin("U103", "12"), pin("U103", "11")
    f1, f4 = pin("U1401", "1"), pin("U1401", "4")
    yP, yN = fo2_lanes(pin)
    xP, xN = f1[0] - 2.19, f1[0] - 1.19                     # C1405's and C1406's columns (36.95, 37.95)
    # (the clock-skew helper, pl_tap5, the coordinator's move) C1405 FO2_C5_DOWN lower and C1406 FO2_C6_UP higher than
    # they stood (C1405 at 62.00 / 61.04, C1406 at 63.60 / 62.64): P's column 0.43 mm shorter, N's strip and FO2_INN
    # 0.28 mm longer, so CLK_FO2's last 1.1 mm closes to 0.4 mm (+2.4 ps); C1406 no higher, as FO2_VREF's via (below)
    # stands between it and FO2_INP
    y5, y6 = f1[1] + 0.75 + FO2_C5_DOWN, f4[1] + 0.85 - FO2_C6_UP        # C1405.1's and C1406.1's rows
    parts["C1405"] = {"CLK_FO2_P": (xP, y5), "FO2_INP": (xP, y5 - 0.96)}
    parts["C1406"] = {"CLK_FO2_N": (xN, y6), "FO2_INN": (xN, y6 - 0.96)}
    t("CLK_FO2_P", [p12, (p12[0], yP), (xP, yP), (xP, y5)], W_CLK); v("CLK_FO2_P", vv["FO2_P"])
    # (layout agent 7's clock-skew helper, 2026-11-26: S2f's 5 GHz skew, P 3.45 mm longer, +20 ps) N takes the long way
    # into C1406.1: on along its lane to the strip between P's column and C1406 (0.59 mm), up it, and in over the pad's
    # top through the gap between C1406's two pads (0.17 mm clear of FO2_INN's), +2.1 mm (C1405.1's pad 0.18 mm above
    # the strip's top since the move)
    xs = (xP + W_CLK / 2 + xN - C0402_ACROSS) / 2           # the strip's middle (37.35)
    yj = y6 - 0.96 + C0402_ALONG + 0.17 + W_CLK / 2         # 0.17 mm under C1406.2's pad (62.99)
    t("CLK_FO2_N", [p11, (p11[0], yN), (xs, yN), (xs, yj), (xN, yj), (xN, y6)], W_CLK)
    t("CLK_FO2_N", [(vv["FO2_N"][0], yN), vv["FO2_N"]], W_CLK); v("CLK_FO2_N", vv["FO2_N"])
    # (the clock-skew helper) and the blocks' second legs, so the pair is whole as planned: FO2_INP from C1405's top pad
    # out along pin 1's line, FO2_INN from C1406's top pad along pin 4's (the router's had left C1405 to the west)
    c5, c6_ = (xP, y5 - 0.96), (xN, y6 - 0.96)
    t("FO2_INP", [c5, (c5[0] + abs(f1[1] - c5[1]), f1[1]), f1], W_CLK)
    t("FO2_INN", [c6_, (c6_[0] + abs(f4[1] - c6_[1]), f4[1]), f4], W_CLK)
    # (the clock-skew helper, pl_tap5) U1401's VREF pins 2 and 3 out between FO2_INP and C1406 to a via of their own,
    # 1.3 mm west of pin 2, and on B to their 100 nF C1407: walled in at the pins in every planned build to now (stamps:
    # FO2_INP's and FO2_INN's pads and FO2_INP's line round them, no via spot the router could reach)
    f2, f3 = pin("U1401", "2"), pin("U1401", "3")
    vr = (f2[0] - 1.294, f2[1])                              # (37.85, 61.75): 0.18 mm clear of C1406.2, 0.18 of FO2_INP
    xt = f2[0] - PIN_TIP - 0.175                             # pin 3 up to pin 2's line just past the pin tips
    t("FO2_VREF", [f2, vr], 0.15)
    t("FO2_VREF", [f3, (xt, f3[1]), (xt, f2[1])], 0.15)
    v("FO2_VREF", vr)
    try:
        c7 = pin("C1407", "1")                               # (on the bottom, placed by the rules)
    except KeyError:
        c7 = None
    if c7 is not None:
        t("FO2_VREF", [vr, (vr[0] - abs(vr[1] - c7[1]), c7[1]), c7], 0.15, layer=2)
    t("GND", [pin("U1401", "5"), vv["FO2_N_GND"]], W_GND); v("GND", vv["FO2_N_GND"])     # (RF corner helper: S3's rule)
    # (2) sampler 0's clock, U1401 Q0 -> U710's CLK pins (which face down), on the top layer: up out of U1401's top pins
    # and left, P on the lower lane, N on the upper, each block on its lane, then up into U710 (P round N's end).  N's lane
    # is 0.4 mm below U710's pin tips, not 0.25: on the old line (C724 at 59.12) U710's VT pin 8 had no way out under it,
    # the router's G0_VT via there and CLK_S0_N's own line to its pull-down shut G0_CKB in at C724.  Pin 8 now leaves
    # along the pin row's front to a via of its own past the corner.  The two legs come out the same length (7.1 mm and
    # the block).  Each leg's pull-down via is on the driver's side
    p15, p14 = pin("U1401", "15"), pin("U1401", "14")
    c6, c7, c8 = pin("U710", "6"), pin("U710", "7"), pin("U710", "8")
    yP1, yN0, yP0 = s0_lanes(pin)
    xb_p, xb_n = c6[0] + 1.65, p14[0] - 2.05                # the blocks' centres (36.0, 38.8), as before
    parts["C723"] = {"CLK_S0_P": (xb_p + 0.48, yP0), "G0_CK": (xb_p - 0.48, yP0)}
    parts["C724"] = {"CLK_S0_N": (xb_n + 0.48, yN0), "G0_CKB": (xb_n - 0.48, yN0)}
    t("CLK_S0_P", [p15, (p15[0], yP1), (xb_p + 0.48, yP0)], W_CLK)
    t("CLK_S0_P", [(vv["S0_P"][0], yP1), vv["S0_P"]], W_CLK); v("CLK_S0_P", vv["S0_P"])
    t("GND", [pin("U1401", "16"), vv["S0_P_GND"]], W_GND); v("GND", vv["S0_P_GND"])      # (RF corner helper: S3's rule)
    t("G0_CK", [(xb_p - 0.48, yP0), (c6[0], yP0), c6], W_CLK)
    t("CLK_S0_N", [p14, (p14[0], yN0), (xb_n + 0.48, yN0)], W_CLK)
    t("CLK_S0_N", [(p14[0], yN0), vv["S0_N"]], W_CLK); v("CLK_S0_N", vv["S0_N"])
    t("G0_CKB", [(xb_n - 0.48, yN0), (c7[0], yN0), c7], W_CLK)
    yv = c8[1] + PIN_TIP + 0.065                             # pin 8 out along the row's front, clear of N's lane
    t("G0_VT", [c8, (c8[0], yv), (vv["G0_VT"][0] - 0.2, yv), vv["G0_VT"]], 0.15); v("G0_VT", vv["G0_VT"])
    # (3) the bit clock's blocks moved (gen/placement.clock_parts: C123 right over RFoutAP, C124 up-right of RFoutAM), so
    # the fanout's VREF pins are shut in between CLK's and CLK_N's lines: their via, down to C125 on the bottom
    v2, v3 = pin("U103", "2"), pin("U103", "3")
    for p in (v2, v3):
        t("Net-(U103-VREF)", [p, (p[0], p[1] + PIN_TIP + 0.17), vv["VREF"]], W_CLK)
    v("Net-(U103-VREF)", vv["VREF"])
    # (4) the reference buffer's input (from the delay chip through C130/C131): its IN0_N termination R120 lies right
    # under pins 7 and 8, its IN0_N pad on pin 7's own straight run, so nothing can come between them (the router had put
    # VAC_REF0's via between pin 7 and R120 where it stood beyond pin 8: U104.7 walled in, every route); IN0_N from
    # R120 down and back under R119 to C131 (PLL_CSB's pull-up R418 moved off that way, gen/placement.py)
    x6, y6 = pin("U104", "6")
    p7, p8 = pin("U104", "7"), pin("U104", "8")
    parts["C130"] = {"DLY_OUT_P": (x6 - 3.29, y6 + 1.49), "Net-(U104-IN0_P)": (x6 - 2.33, y6 + 1.49)}
    parts["C131"] = {"DLY_OUT_N": (x6 - 3.29, y6 + 2.49), "Net-(U104-IN0_N)": (x6 - 2.33, y6 + 2.49)}
    xr, yr = p7[0] + 0.12, p7[1] + 1.6
    parts["R120"] = {"Net-(U104-IN0_N)": (xr, yr), "Net-(U104-VAC_REF0)": (xr + 1.02, yr)}
    yb = y6 + 3.34                                           # under R418's old spot, 0.18 mm clear of R119's row
    t("Net-(U104-IN0_N)", [p7, (p7[0], yr)], W_CLK)
    t("Net-(U104-IN0_N)", [(xr, yr), (xr, yb), (x6 - 1.65, yb), (x6 - 2.33, y6 + 2.49)], W_CLK)
    # (5) the monitor sampler's clock (U1401 Q2 -> U1403, CLK_SM): out of U1401's Q2 pins to the right on the top layer,
    # P (the upper pin) to the outer via, each via with its 100 ohm pull-down on the bottom; the router takes the pair
    # down the centre column on In2 (routes.IN2_FIRST's way) to the two vias by U1403's blocks, which stand straight out
    # from its CLK pins on the bottom (P's block the lower, as its CLK pin is)
    q10, q9 = pin("U1401", "10"), pin("U1401", "9")
    t("CLK_SM_P", [q10, vv["SM_P0"]], W_CLK); v("CLK_SM_P", vv["SM_P0"])
    t("CLK_SM_N", [q9, vv["SM_N0"]], W_CLK); v("CLK_SM_N", vv["SM_N0"])
    v("GND", vv["SM_GND"])                                   # (RF corner helper: S3's 1 mm rule, both vias)
    ck, ckb = pin("U1403", "6"), pin("U1403", "7")
    # (layout agent 7's swap helper, 2026-11-26) each block's line side named by the netlist's net on it: rp8 crosses the
    # clock at the blocks' entries (CLK_SM_N into C1421, CLK's block; the twist check), so the via the plan calls SM_P1
    # (the outer, C1421's) then carries CLK_SM_N and the pair runs straight from U1401 on In2
    sm_in = {"SM_CK": pin_net("C1421", "1") or "CLK_SM_P", "SM_CKB": pin_net("C1422", "1") or "CLK_SM_N"}
    for net, inner, vk, p in (("SM_CK", sm_in["SM_CK"], "SM_P1", ck), ("SM_CKB", sm_in["SM_CKB"], "SM_N1", ckb)):
        yb_ = vv[vk + "y"]
        xi = p[0] - PIN_TIP                                   # the pin's tip (U1403 on the bottom, CLK facing west)
        t(net, [p, (xi - 0.1, p[1]), (xi - 0.4, yb_), (vv["SM_BLK"], yb_)], W_CLK, layer=2)
        t(inner, [(vv["SM_BLK"] - 0.96, yb_), vv[vk]], W_CLK, layer=2); v(inner, vv[vk])
    # (6) its input: SM_D straight down out of D to a via (the router brings it up from the switch's 10 nF on In2) and
    # D-bar into its 10 nF (C1417) on the bottom; its outputs straight up into their 100 nF blocks to DCU1 (RX2)
    d, db = pin("U1403", "2"), pin("U1403", "3")
    t("SM_D", [d, vv["SM_D"]], W_CLK, layer=2); v("SM_D", vv["SM_D"])
    t("SM_DB", [db, (db[0], db[1] + PIN_TIP + 0.2), (vv["DB_CAP"][0], vv["DB_CAP"][1] - 0.48)], W_CLK, layer=2)
    q, qb = pin("U1403", "11"), pin("U1403", "10")
    for net, p, k in (("SM_Q", q, "Q"), ("SM_QB", qb, "QB")):
        xb_, yb_ = vv[k + "_BLK"]
        t(net, [p, (p[0], p[1] - PIN_TIP - 0.2), (xb_, yb_ + 0.48)], W_CLK, layer=2)
        t(net, [(xb_, yb_ + 0.48), (vv[k + "_PU"][0], yb_ + 0.48)], W_CLK, layer=2)   # its 49.9 ohm pull-up beside
    # (7) (output helper, 2026-11-26, the coordinator's tap rule: a tap's pad on its line, the line running into it)
    # the reference buffer's OUT2+ (U104.13, REFBUF_OUT2_P): along the pin row past the corner, up into the pair's
    # 100 ohm R123 and straight on into the REFCLK TP's 470 ohm R124 (gen/placement: R124 in line with R123), so the
    # TP's pad is the line's last node, not a stub off it.  (The router had joined R124 by a 45-degree stub off a run
    # along the pins.)  Its parts stand only after this plan's first use in placement: skipped until they do.
    try:
        q13, r1, r2 = pin("U104", "13"), pin("R123", "1"), pin("R124", "1")
    except KeyError:
        q13 = None
    if q13 is not None:
        t("REFBUF_OUT2_P", [q13, (r1[0], q13[1]), r1, r2], W_CLK)
    return parts, cu


PIN_TIP = 0.419       # a 0.5 mm QFN-16 pin's tip from its pad centre (the ADCLK944's, the NB7V52M's, the LMK1D1204's)
C0402_ALONG, C0402_ACROSS = 0.28, 0.31   # an 0402 pad's half extent along the part's axis and across it (0.56 x 0.62)
FO2_C5_DOWN, FO2_C6_UP = 0.43, 0.20      # (the clock-skew helper, pl_tap5) C1405 lower, C1406 higher: clocks() says why
# (the clock-skew helper, pl_tap5, the coordinator's move) each lane's injection resistors R?13 / R?14 this far north of
# gen/placement.revb_parts' D-row rule (D's row, 1.0 below it), so CLK_S1_P's pull-down R1407 fits on the top between
# R814 and C823 (g1_clock_legs): their courtyards had left 0.87 mm, an 0402's is 0.94
D_ROW_NORTH = {0: (0.0, 0.0), 1: (0.05, 0.09)}
R0402_PITCH = 1.02                       # an 0402 resistor's pad centres (this library's R_0402_1005Metric)


def fo2_lanes(pin):
    """CLK_FO2's two lanes between U103's top pin tips and U1401's bottom ones: (P's y, N's y)."""
    lo, hi = pin("U103", "12")[1] - PIN_TIP, pin("U1401", "5")[1] + PIN_TIP
    g = (lo - hi - 2 * W_CLK) / 3
    return lo - g - W_CLK / 2, hi + g + W_CLK / 2


def s0_lanes(pin):
    """Sampler 0's clock lanes: P's (0.175 mm clear of U1401's top pin tips), N's, and P's at its block (the same)."""
    yP1 = pin("U1401", "15")[1] - PIN_TIP - 0.175 - W_CLK / 2
    yN0 = yP1 - W_CLK - 0.38             # C724 on it: its pads 0.17 mm over P's lane, its court clear of both chips'
    return yP1, yN0, yP1


def clock_vias(pin):
    """The vias clocks() lays for the bottom's pull-downs, caps and blocks, by name, and the blocks' places: shared with
    gen/placement.ecp5_rf_parts, which stands the parts at them."""
    out = {}
    yP, yN = fo2_lanes(pin)
    f1 = pin("U1401", "1")
    out["FO2_P"] = (f1[0] - 2.19, yP)                        # P's lanes' corner (R115 below it)
    out["FO2_N"] = (f1[0] - 0.39, pin("U1401", "4")[1] + 0.8)  # N's, a stub up from its lane left of U1401's corner
    yP1, yN0, yP0 = s0_lanes(pin)
    out["S0_P"] = (pin("U1401", "16")[0] - 0.55, yP1 + 0.4)  # a stub down off P's lane by U1401's corner pin (R1405)
    # (RF corner helper, 2026-11-26) the ground vias S3's 1 mm rule wants by CLK_FO2_N's and CLK_S0_P's vias: the only free
    # spots are at U1401's two west corners, each on a ground pin of the chip (pin 5 at the bottom-left, pin 16 at the
    # top-left), so each is that pin's ground via too; inside the courtyard, past the pin ring (the return-via search
    # keeps out of every chip's courtyard, so found none: place_rf's reports)
    g5, g16 = pin("U1401", "5"), pin("U1401", "16")
    out["FO2_N_GND"] = (g5[0] - 0.35, g5[1] + 0.194)        # (39.50, 63.65): 0.75 mm from FO2_N's via
    out["S0_P_GND"] = (g16[0] - 0.07, g16[1] + 0.206)       # (39.78, 60.75): 0.69 mm from S0_P's via, on pin 16's end
    out["S0_N"] = (pin("U1401", "14")[0], yN0 - 0.62)        # straight up from pin 14 past N's lane (R1406)
    c8 = pin("U710", "8")
    out["G0_VT"] = (c8[0] + 1.1, c8[1] + PIN_TIP - 0.135)    # U710's VT pin 8 to its own via past the corner
    v2, v3 = pin("U103", "2"), pin("U103", "3")
    out["VREF"] = ((v2[0] + v3[0]) / 2, v2[1] + PIN_TIP + 0.27)   # C125 east of it on the bottom, clear of U1405
    q10, q9 = pin("U1401", "10"), pin("U1401", "9")
    # (RF corner helper, 2026-11-26: P's via 0.3 mm in, 1.95 not 2.25, so a ground via fits down-right of it between
    # C824's pad (top) and U1405's pin 4 (bottom), where R1409 and the S1 blocks had boxed it in: S3's 1 mm rule)
    out["SM_P0"] = (q10[0] + 1.95, q10[1])                   # P to the outer via, N to the inner (R1409, R1410)
    out["SM_N0"] = (q9[0] + 1.45, q9[1])                     # (RF corner helper: 1.45, not 1.25: Q2_N's In2 run, clocks)
    # (layout agent 7, 2026-11-26: Q2_GND's case, 13.1) at 0.72 mm from N's via its centre was inside N's In4 hole
    # (0.67 needed, the floor 0.7); 0.08 mm lower: 0.986 from P's (P's holes whole), 0.77 from N's (N's In4 0.72), 0.63
    # from DCLK_DECL's via (tap1b's)
    out["SM_GND"] = (out["SM_P0"][0] + 0.104, out["SM_P0"][1] + 0.98)  # (44.11, 63.23)
    # (RF corner helper, 2026-11-26) U103's Q2 vias and their ground via (clocks() says why)
    p10, p9 = pin("U103", "10"), pin("U103", "9")
    out["Q2"] = (p10[0] + 2.13, p10[1] - 0.894)              # (42.38, 64.35): P's lane 0.475 mm above the pin tips
    out["Q2_N"] = (p9[0] + 2.08, p9[1] - 0.404)              # (42.83, 64.84): N's lane on the tips' line, 0.17 mm
    #                                                          clear of R117's ground pad (top)
    out["Q2_GND"] = (out["Q2"][0] - 0.18, out["Q2_N"][1] + 0.49)  # (42.20, 65.33): 0.996 mm from P's via, 0.80 from N's
    # (layout agent 6, 2026-11-26, the coordinator's ground-via rule) 0.1 mm west of 42.30: KiCad joins a ground via to a
    # fill only with its centre outside the fast vias' antipads (gen/antipads.py), and at 0.72 mm it sat inside N's (0.8 on
    # In3, 0.9 on In4), joined on neither.  Here P's stay whole (0.996 >= 0.9 + 0.05) and N's shrink to 0.75 for it;
    # 0.39 mm from N's F escape, 0.24 from C126 on B, 0.996 from P's via (the 1.0 mm rule)
    ck, ckb = pin("U1403", "6"), pin("U1403", "7")
    blk = ck[0] - PIN_TIP - 0.745                             # the blocks' pin-side pads, 0.06 mm clear of U1403's court
    out["SM_BLK"] = blk
    sgn = 1.0 if ck[1] > ckb[1] else -1.0                     # CLK's block on CLK's side of the pair
    out["SM_P1y"], out["SM_N1y"] = ck[1] + sgn * 0.35, ckb[1] - sgn * 0.35
    out["SM_P1"] = (blk - 0.96 - 1.2, out["SM_P1y"])          # P's via the outer, so N's comes in clear of it on In2
    out["SM_N1"] = (blk - 0.96 - 0.6, out["SM_N1y"])
    d, db = pin("U1403", "2"), pin("U1403", "3")
    out["SM_D"] = (d[0], d[1] + PIN_TIP + 0.97)              # straight down out of D
    out["DB_CAP"] = (db[0] - 0.25, db[1] + PIN_TIP + 1.25)   # C1417's centre, below D-bar
    q, qb = pin("U1403", "11"), pin("U1403", "10")
    out["Q_BLK"] = (q[0] + 0.45, q[1] - PIN_TIP - 1.25)      # the 100 nF blocks' centres, straight up, 1.2 mm apart,
    out["QB_BLK"] = (qb[0] - 0.25, qb[1] - PIN_TIP - 1.25)   # each 49.9 ohm pull-up beside its block, outward
    out["Q_PU"] = (q[0] + 1.6, out["Q_BLK"][1])               # (FL3403's courtyard 0.08 mm east)
    out["QB_PU"] = (qb[0] - 1.45, out["QB_BLK"][1])
    # the bottom-side parts at the vias: ref -> (net, via, its pad on that net, the axis and the way to its other pad)
    out["AT"] = {}
    # (RF corner helper, 2026-11-26) and U103's Q2 pull-downs at their moved vias: R114 west of P's, in the strip between
    # U1401.8's and U103's P26 capacitors under the band (its ground pad on B.Cu's fill), R113 down-right of N's, between
    # Q2_GND and U1405's input capacitor C1434 (each an explicit axis and way: (ref, net, via, dx, dy, axis, toward))
    for e in (("R115", "CLK_FO2_P", "FO2_P", 0.0, 0.66), ("R116", "CLK_FO2_N", "FO2_N", 0.0, -0.66),
              ("R1405", "CLK_S0_P", "S0_P", -0.66, 0.0), ("R1406", "CLK_S0_N", "S0_N", 0.66, 0.0),
              # (RF corner helper: the two vias now 0.7 mm apart diagonally: R1410 0.3 mm west of N's, R1409 up from P's
              # beside it, not down, so the ground via both share, SM_GND, stands below P's)
              ("R1409", "CLK_SM_P", "SM_P0", 0.21, -0.66, "y", -1), ("R1410", "CLK_SM_N", "SM_N0", -0.3, -0.66, "y", -1),
              ("C125", "Net-(U103-VREF)", "VREF", 0.65, 0.0),
              # (layout agent 6, 2026-11-26, S1b's q2_abut: the B.Cu branch cost the via node -21 dB) each line pad abuts
              # its via's ring, 0.5 mm centre to centre (0.005 mm gap, the pod's TAP_PAD), no stub: R114 west of P's,
              # R113 east of N's (0.195 mm from the ground via at (43.55, 64.10) on B, 0.32 from U104 IN1_N's via)
              ("R114", "Net-(U103-Q2)", "Q2", -0.50, 0.0, "x", -1), ("R113", "Net-(U103-Q2_N)", "Q2_N", 0.50, 0.0, "x", 1)):
        ref, net, via, dx, dy = e[:5]
        vx, vy = out[via]
        out["AT"][ref] = (net, (vx, vy), (vx + dx, vy + dy)) + (e[5:] or ("x" if dx else "y", 1 if (dx + dy) > 0 else -1))
    return out


def sampler_d(lane, exit_, d_pin):
    """The chain's last stretch: from the output can's exit via (front_end) along In2 to a via beside the sampler's D
    pin, then into D along its axis."""
    cu = []
    vd = (d_pin[0] - 1.05, d_pin[1])                          # D faces left (both samplers at rot 0)
    if lane == 0:
        pts = [exit_, (exit_[0] + 0.95, exit_[1] + 0.95), (exit_[0] + 0.95, 53.6), (vd[0], 55.6), vd]
    else:
        pts = [exit_, (vd[0], exit_[1] + abs(vd[0] - exit_[0])), vd]
    # (RF corner helper, 2026-11-26) the D via's ground via 0.73 mm off it, down-left (S3's 1 mm rule), with D-bar's line
    # (pin 3, 0.5 mm below D) planned past it into R?14's pad (gen/placement.revb_parts: 1.94 mm left, 1.0 below D): the
    # old ground via, 1.1 mm up-left at (vd - 0.8, vd - 0.75), was refused in every build on the MMCX pick-off R?19's D
    # pad, and place_rf.return_vias' stand-in south-east of the via walled D-bar in at the pin (G0_DB, G1_DB: TRIAL)
    g = (vd[0] - 0.194, vd[1] + 0.7)
    x, y = d_pin
    db = [(x, y + 0.5), (x - 0.594, y + 0.5), (x - 0.844, y + 1.2), (x - 1.8, y + 1.2)]
    if D_ROW_NORTH[lane][1]:                                 # (the clock-skew helper, pl_tap5) on into R?14's moved pad
        db.append((x - 1.94, y + 1.0 - D_ROW_NORTH[lane][1]))
    cu.append(("track", "G%d_D" % lane, 1, pts, W_RF_IN2))
    cu.append(("via", "G%d_D" % lane, vd))
    cu.append(("via", "GND", g))
    cu.append(("track", "G%d_D" % lane, 0, [vd, d_pin], W))
    cu.append(("track", "G%d_DB" % lane, 0, db, W_CLK))
    return cu


_PIN_NETS = {}


def pin_net(ref, num):
    """(switch helper, 2026-11-26) the net (its last path component) on ref's pin num in the netlist the build reads
    (DRONECHIRP_HW_FROZEN's, else hardware/checks/netlist.net), or None.  mux_lines names its copper by the pins' nets:
    a frozen netlist may wire a mux's channel P/N-swapped (rp6 on: U?12; rp8 on: U?11 too)."""
    if not _PIN_NETS:
        import os
        import re
        fz = os.environ.get("DRONECHIRP_HW_FROZEN")
        path = os.path.join(fz, "netlist.net") if fz else \
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hardware", "checks", "netlist.net")
        _PIN_NETS[None] = None
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            return None
        for blk in re.split(r"\n\t\t\(net\n", text[text.find("(nets"):])[1:]:
            m = re.search(r'\(name "([^"]*)"\)', blk)
            if m:
                for r, n in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', blk):
                    _PIN_NETS[(r, n)] = m.group(1).split("/")[-1]
    return _PIN_NETS.get((ref, num))


def mux_lines(pin):
    """Lane 1's sampler outputs, from their coupling capacitors to the RX mux U811 (at rot 270 its B0 pins, 14 = MQB and
    15 = MQ, face down).  C830 (MQ) sits above the mux's west end and C831 (MQB) below it, so the two cross once: MQB
    runs straight in on the top layer, MQ drops through a via between Q501's emitter and collector pads (that heater
    transistor lies under the mux on B.Cu), runs on In2 past Q501's pad column and comes up beside pin 15 (on B.Cu,
    the first try, it ran between Q501's collector pin and its tab, which could then not be joined).  The
    router had taken MQ round three sides of the mux on the top layer and walled LOOP1_P/N in at pins 18 and 19 (every
    rev B route).  pin(ref, num) -> (x, y).  Returns the copper."""
    cu = []
    c_mq, c_mqb = pin("C830", "2"), pin("C831", "2")
    p14, p15 = pin("U811", "14"), pin("U811", "15")
    # (switch helper) the MQ / MQB crossing below is drawn for U811's channel wired straight (pin 14 MQB, 15 MQ, rp7 and
    # before); with rp8's P/N-swapped wiring the sampler's outputs run straight and this plan does not apply
    mq_x = pin_net("U811", "14") in (None, "G1_MQB")
    if mq_x:
        cu.append(("track", "G1_MQB", 0, [c_mqb, (p14[0], c_mqb[1]), p14], W_CLK))
    v1 = (c_mq[0] + 0.9, c_mq[1] + 0.33)                      # between Q501's E and C pads: 0.175 mm to each
    v2 = (p15[0] + 0.15, p15[1] + 1.1)                         # below pin 15, clear of MQB's line and pin 16
    xb = p14[0] + 0.15                                          # 0.45 mm east of Q501's pad column
    if mq_x:
        cu.append(("track", "G1_MQ", 0, [c_mq, v1], W_CLK))
        cu.append(("via", "G1_MQ", v1))
        cu.append(("track", "G1_MQ", 1, [v1, (xb, v1[1]), (xb, v2[1] - 0.5), v2], W_RF_IN2))    # 50 ohm on In2 (ECP5 stack)
        cu.append(("via", "G1_MQ", v2))
        cu.append(("track", "G1_MQ", 0, [v2, p15], W_CLK))
    else:
        # (layout agent 7's swap helper, 2026-11-26, rp8: U811 wired P/N-swapped, 14 = MQ, 15 = MQB) the pair straight
        # on the top, no via: MQ from C830's top pad east and down past the mux's west-end pins (0.4 mm clear of pins
        # 10/11) and in under pins 12-13 to pin 14; MQB from C831's bottom pad east 0.38 mm below MQ to pin 15, the two
        # nested L's (no crossing).  MQB's run carries a bump south (half the legs' difference each way) so the two
        # are the same length.  Pin 11 (GND), its west side now MQ's, is tied to the exposed pad by a stub under the body
        p11 = pin("U811", "11")
        xw, yb = p11[0] - 0.8, p14[1] + 0.58
        mq = [c_mq, (xw - 0.4, c_mq[1]), (xw, c_mq[1] + 0.4), (xw, yb - 0.3), (xw + 0.3, yb), (p14[0], yb), p14]
        ym = yb + 0.38
        mqb = [c_mqb, (c_mqb[0], ym), (p15[0], ym), p15]

        def plen(pts):
            return sum(((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5 for p, q in zip(pts, pts[1:]))
        h = (plen(mq) - plen(mqb)) / 2
        if h > 0.05:
            x0 = xw + 0.45
            mqb = mqb[:2] + [(x0, ym), (x0, ym + h), (x0 + 0.6, ym + h), (x0 + 0.6, ym)] + mqb[2:]
        cu.append(("track", "G1_MQ", 0, mq, W_CLK))
        cu.append(("track", "G1_MQB", 0, mqb, W_CLK))
        cu.append(("track", "GND", 0, [p11, (p11[0] + 0.85, p11[1])], W_CLK))
    # LOOP1_P (pin 19, the outer) and LOOP1_N (18) leave as a pair, P turning east first and N below it: the router had
    # run N east under pin 19 and walled P in (every rev B route, pin 19 in 47 cells).  The router goes on from the ends.
    # (switch helper) each leg named by its pin's net: rp8 wires U?11's channel P/N-swapped (19 = N, 18 = P); the two
    # nested L's do not cross whichever is which
    p18, p19 = pin("U811", "18"), pin("U811", "19")
    n18, n19 = pin_net("U811", "18") or "LOOP1_N", pin_net("U811", "19") or "LOOP1_P"
    cu.append(("track", n19, 0, [p19, (p19[0], p19[1] + 0.4), (p19[0] + 1.05, p19[1] + 0.4)], W_CLK))
    cu.append(("track", n18, 0, [p18, (p18[0], p18[1] + 0.8), (p19[0] + 1.05, p18[1] + 0.8)], W_CLK))
    # (switch helper, 2026-11-26) lane 0's pair at U711 (rot 270, B0 pins 18 / 19 facing down, as U811's): gate tap1b
    # walled LOOP0_P in at pin 19 (LOOP0_N's router line ran under it to a via, G1_VT's line east of it).  Lane 0's line
    # comes from the tap switch U712, far to the south-west, and under these pins the bottom is the heater R533's pad
    # and In2 carries Q2's planned 50 ohm line (x 42.5; no other net's via within 1.2 mm of it, launch_check --in2): so
    # both legs drop and turn south-west together on the top, N's (the inner) to a via 1.25 mm west of its pin and P's
    # past it to one 0.65 mm east and 0.3 mm lower, 1.25 mm west of Q2's line; one ground via below them within 1 mm of
    # both (launch_check --return-vias).  The router takes the pair on from the vias.
    # (Each leg is named by its pin's net: "N" and "P" below are rp6's pins 18 and 19; rp8 swaps them, and the geometry
    # serves either.)
    p18, p19 = pin("U711", "18"), pin("U711", "19")
    n18, n19 = pin_net("U711", "18") or "LOOP0_N", pin_net("U711", "19") or "LOOP0_P"
    vn = (p18[0] - 1.25, p18[1] + 1.30)
    vp = (p19[0] - 1.10, p19[1] + 1.60)
    cu.append(("track", n18, 0, [p18, (p18[0], p18[1] + 0.55), vn], W_CLK))
    cu.append(("via", n18, vn))
    cu.append(("track", n19, 0, [p19, (p19[0], p19[1] + 0.55), (p19[0] - 0.5, p19[1] + 1.05), vp], W_CLK))
    cu.append(("via", n19, vp))
    cu.append(("via", "GND", (vp[0] - 0.4, vp[1] + 0.6)))
    # (switch helper, 2026-11-26) the loop lines' other end, at the tap switches U712 / U812 (P28 option Y; on the bottom,
    # turned 270: B0p pin 19 carries N, B0n pin 18 P, gen/sch_gnss.py): gate sw2 routed N first and walled P in at pin
    # 18 on both lanes.  Each leg goes down to a via of its own, N's south-west, P's further south, 0.75 mm or more apart;
    # a ground via within 1 mm of each, below y 67.2 where In2 is ground again (In2 carries the +2V5_CML pour over the
    # flip-flops down to y 67.0: a return via inside it is not on In2's ground, launch_check's GND VIA UNJOINED, gate
    # sw3; lane 1's P uses the stitching row).  Lane 0's vias sit between BANK_A_IN's launch ground vias and the filter
    # switch U206's pads (top); lane 1's between the heater R547's pad, the balun's pin-2 ground via and U306's pads.
    # The router takes each line on from its vias.
    for lane, (dn, dp, gnd, kn, kp) in enumerate((
            ((-0.53, 1.01), (-0.38, 1.41), [(0.47, 1.71, "18"), (-0.93, 1.66, "19")], 0.60, 1.03),
            ((-0.78, 0.66), (-0.28, 1.71), [(-0.58, 1.61, "19")], 0.35, 1.26))):
        try:
            q19, q18 = pin("U%d12" % (7 + lane), "19"), pin("U%d12" % (7 + lane), "18")
        except KeyError:
            continue                                         # (no option Y in this netlist)
        vn, vp = (q19[0] + dn[0], q19[1] + dn[1]), (q18[0] + dp[0], q18[1] + dp[1])
        m19 = pin_net("U%d12" % (7 + lane), "19") or "LOOP%d_N" % lane
        m18 = pin_net("U%d12" % (7 + lane), "18") or "LOOP%d_P" % lane
        cu.append(("track", m19, 2, [q19, (q19[0], q19[1] + kn), vn], W_CLK))
        cu.append(("via", m19, vn))
        cu.append(("track", m18, 2, [q18, (q18[0], q18[1] + kp), vp], W_CLK))
        cu.append(("via", m18, vp))
        for gx, gy, ref in gnd:
            q = q18 if ref == "18" else q19
            cu.append(("via", "GND", (q[0] + gx, q[1] + gy)))
    return cu


def g1_clock_legs(pin):
    """(RF corner helper, 2026-11-26) Sampler 1's clock from its blocks into its CLK pins (U810 pins 6 and 7, facing
    down): G1_CK from C823's far pad right along its row, 0.29 mm under C824's pads, then up into pin 6; G1_CKB from C824's
    far pad right and up into pin 7, beside it.  Routed alone on the planned copper (TRIAL, diag_rp) G1_CK was walled in
    at C823.2 in 0.0 s: the fan-out had put a +3V3_RF via (U1405's supply, bottom) at (46.2, 61.1), between C823 and
    U810's pin 6, and Q2's In2 pair (1.2 mm via ban) leaves no other via spot there.  C823/C824 are placed after
    gen/placement.revb_parts, so this is laid with u104_supply's extras and kept clear by place_rf.rework."""
    try:
        a, b = pin("C823", "2"), pin("C824", "2")
        p6, p7 = pin("U810", "6"), pin("U810", "7")
    except KeyError:
        return []
    # (layout agent 7's clock-skew helper, 2026-11-26: S2f's 5 GHz skew) and the legs into the blocks (U1401 Q1, pins 12
    # and 11, straight along their pins' lines into C823.1 / C824.1, as the router laid them), so the pair is whole as
    # planned; then P, whose block stands 1.9 mm nearer the driver, is 1.2 mm short (-5.3 ps, matched by tune.py's bump
    # until now): G1_CK gets that bump here, a 0.35 mm jog north 1.1 mm past C823.2 (clear of U810's pin 5 by 0.39 mm),
    # its height half the two legs' difference (0.6 mm).  Every pad is entered the same way on both legs.
    q12, q11 = pin("U1401", "12"), pin("U1401", "11")
    c1, d1 = pin("C823", "1"), pin("C824", "1")
    s1p = [q12, (c1[0] - abs(c1[1] - q12[1]), q12[1]), c1]
    s1n = [q11, (d1[0] - abs(d1[1] - q11[1]), q11[1]), d1]
    ck, ckb = [a, (p6[0], a[1]), p6], [b, (p7[0], b[1]), p7]

    def plen(pts):
        return sum(((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5 for p, q in zip(pts, pts[1:]))
    h = (plen(s1n) + plen(ckb) - plen(s1p) - plen(ck)) / 2
    if h > 0.05:
        x0 = a[0] + 1.11
        ck = [a, (x0, a[1]), (x0, a[1] - h), (x0 + 0.35, a[1] - h), (x0 + 0.35, a[1]), (p6[0], a[1]), p6]
    return [("track", "CLK_S1_P", 0, s1p, W_CLK), ("track", "CLK_S1_N", 0, s1n, W_CLK),
            ("track", "G1_CK", 0, ck, W_CLK),
            ("track", "G1_CKB", 0, ckb, W_CLK)] + s1_pulldowns(pin)[1]


def s1_pulldowns(pin):
    """(The clock-skew helper, pl_tap5, the coordinator's move.)  Sampler 1's clock's 100 ohm pull-downs on the top at
    their blocks' driver-side pads, as short stubs (S2f: R1407 had stood under G1_D's In2 line on the bottom, joined to
    nothing in every build, and R1408 on a 4.66 mm stub; 11.3 ps in sim/clock_paths.py, 1.3 ps modelled this way): R1407
    straight north of C823.1 between R814 (D_ROW_NORTH) and C823, its ground pad east with a via abutting it (0.17 mm
    clear of R1431's pads on the bottom); R1408 straight south of C824.1, 0.38 mm east of it (DCLK_DECL's via), its
    ground on a via 0.9 mm west (U1405's pins are under the pad).  Ground vias need no In2 ban (they join In3's fill);
    a signal via here would stand on Q2's In2 run.  Returns ({ref: {net: (x, y)}}, copper); gen/placement.py stands the
    parts on the pads given."""
    try:
        c1, d1 = pin("C823", "1"), pin("C824", "1")
    except KeyError:
        return {}, []
    r7p = (c1[0], c1[1] - 0.94)                              # 0.31 mm of track between the pads; courtyards 0.01 clear
    r7g = (r7p[0] + R0402_PITCH, r7p[1])
    v7 = (r7g[0] + 0.484, r7g[1])
    r8n = (d1[0] + 0.384, d1[1] + 0.9)
    r8g = (r8n[0], r8n[1] + R0402_PITCH)
    v8 = (r8g[0] - 0.9, r8g[1] + 0.33)
    parts = {"R1407": {"CLK_S1_P": r7p, "GND": r7g}, "R1408": {"CLK_S1_N": r8n, "GND": r8g}}
    cu = [("track", "CLK_S1_P", 0, [c1, r7p], W_CLK), ("track", "GND", 0, [r7g, v7], W_GND), ("via", "GND", v7),
          ("track", "CLK_S1_N", 0, [d1, r8n], W_CLK), ("track", "GND", 0, [r8g, v8], W_GND), ("via", "GND", v8)]
    return parts, cu


def ref_sqin_via(pin):
    """(RF corner helper, 2026-11-26) The squarer's input (U101 pin 3, REF_SQIN, the reference sine from R1425's tap and
    C101) to a via of its own 0.48 mm past its pin's tip: routed alone on the planned copper (TRIAL, diag_rp) it was
    walled in at the pin (61 cells), the fan-out having put the vias of its neighbours (FILTA, +3V3_RF, IN-, GND, FILTB)
    in a row under the pin row with their stubs across its way out; with a via the router takes it on from inner
    layers."""
    try:
        p = pin("U101", "3")
    except KeyError:
        return []
    v = (p[0], p[1] + 1.2)
    return [("track", "REF_SQIN", 0, [p, v], W_CLK), ("via", "REF_SQIN", v)]


def refclk_cross(pin):
    """(layout agent 7's swap helper, 2026-11-26; the twist check, the coordinator's decision for rp8) REFCLK's and
    REFCLK1's legs cross once, by plan, at their DC blocks' U104 side, so each runs straight from U104 (whose OUT0 / OUT3
    pairs have P on the side the blocks have N) and keeps its polarity.  At each pair (P's block west, N's 1.1 mm east,
    upright, the U104 side pads south): P straight down on F.Cu to a via (V_P), then on In2 south-east under N's line to a
    via (V_P2) on N's side; N down on F.Cu, south-west over P's In2 line to a via (V_N) on P's side, 0.75 mm west of V_P2.
    The router takes the pair on from V_N / V_P2 (N west, P east: straight to U104).  The legs come out 0.1-0.25 mm apart
    in length.  Two ground vias (S3's rule, HANDOFF_ROUTING 13.1): one 0.85-0.87 mm from V_P and V_N, one 0.76-0.78 mm
    from V_P2, each 0.75 mm or more from every fast via.  REFCLK's cross is right under its blocks; REFCLK1's 4.4 mm lower
    (its blocks' south side has C1040 on the bottom and the FPGA decoupling's GND via at (48.9, 0.0)): both legs on
    F.Cu to there, N stepping 0.4 mm west round that via."""
    cu = []
    for (cp, cn), drop in ((("C135", "C136"), 0.0), (("C139", "C140"), 4.42)):
        try:
            a, b = pin(cp, "1"), pin(cn, "1")
        except KeyError:
            continue
        np_ = pin_net(cp, "1") or ("Net-(U104-OUT0_P)" if cp == "C135" else "Net-(U104-OUT3_P)")
        nn = pin_net(cn, "1") or ("Net-(U104-OUT0_N)" if cn == "C136" else "Net-(U104-OUT3_N)")
        x, y = a[0], a[1] + drop                      # the cross's origin: P's pad, or the end of the legs' run down
        xn = b[0]                                    # N's column (1.1 mm east)
        vp, vn, vp2 = (x, y + 0.87), (x + 0.3, y + 2.22), (xn - 0.05, y + 2.22)
        if drop:                                      # (REFCLK1) N west round the GND via under C140's south, then back
            pre_n = [b, (xn, b[1] + 1.32), (xn - 0.4, b[1] + 1.72), (xn - 0.4, b[1] + 2.92), (xn, b[1] + 3.32)]
        else:
            pre_n = [b]
        cu.append(("track", np_, 0, [a, vp], W_CLK))
        cu.append(("via", np_, vp))
        cu.append(("track", np_, 1, [vp, (vp2[0], vp2[1] - 0.3), vp2], W_CLK))
        cu.append(("via", np_, vp2))
        cu.append(("track", nn, 0, pre_n + [(xn, y + 0.57), (x + 0.3, y + 1.37), vn], W_CLK))
        cu.append(("via", nn, vn))
        cu.append(("via", "GND", (x - 0.35, y + 1.67)))
        cu.append(("via", "GND", ((xn + 0.65, y + 1.92) if not drop else (xn + 0.3, y + 1.52))))
    return cu


def u104_supply(pin):
    """The reference buffer's VDD (U104 pin 5, +3V3_RF) to its 100 nF underneath (C133, on B.Cu): a via 0.74 mm below the
    pin, between the IN0_P line and R119, and a stub on B.Cu into C133's pad.  Its fan-out had found no via spot there,
    and the router's VAC_REF line then ran under the stub's end: +3V3_RF walled in at pin 5 in nearly every rev B route
    and even with nothing else routed (2026-11-24).  pin(ref, num) -> (x, y)."""
    p5, c1 = pin("U104", "5"), pin("C133", "1")
    v = (p5[0], p5[1] + 0.74)
    # (the layout rework agent's RF fork, 2026-11-26) and P26's pin-to-capacitor copper with it: routes.revb_copper lays
    # what this returns, so the clock parts' decoupling rides here without a change to gen/routes.py
    return [("track", "+3V3_RF", 0, [p5, v], W), ("via", "+3V3_RF", v), ("track", "+3V3_RF", 2, [v, c1], W)] + \
        p26_copper(pin) + return_vias() + g1_clock_legs(pin) + ref_sqin_via(pin) + refclk_cross(pin)


def return_vias():
    """The fast vias' ground vias (S3's 1 mm rule) that gen/place_rf.return_vias chose with every part placed, from the
    placement's JSON (DRONECHIRP_PLACEMENT, else build/placement.json; none if it has no "return_vias")."""
    import json, os
    path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "build", "placement.json")
    try:
        rv = json.load(open(path)).get("return_vias", [])
    except (OSError, ValueError):
        return []
    return [("via", "GND", (x, y)) for _net, x, y in rv]


P26_BOTTOM = ("U1403",)       # the bottom-side chip among P26's (its capacitors stand beside it on its own side)
P26_W = 0.25                  # a supply pin's stub (the pins are 0.25 mm wide at 0.5 mm pitch)


def p26_copper(pin, done=None):
    """PARITY P26 (gen/p26.py; gen/place_rf.p26 places the parts): for a top chip, its supply pin's stub on F.Cu to a via
    0.35 mm past the pin's tip, the 100 pF's supply pad on that via on the bottom, a B.Cu tie to the 100 nF's supply pad
    beside it; each capacitor's ground pad tied on B.Cu to the chip's paddle vias when it stands under the chip
    (routing.ep_vias' grid: 0.8 mm, so 5 x 5 under the LMX2572 and one under a 3 mm QFN), else a via in the pad.  For
    U1403 (bottom) the same ties on B.Cu with no via at the pin.  A capacitor the placement could not stand at its pin
    (its supply pad more than 1 mm from the pin) gets nothing here: the router joins it.  Every capacitor's pad 1 is its
    rail (the sheets draw them rail up).

    (RF corner helper, 2026-11-26) `done` (else the placement JSON's "p26", written by gen/place_rf.p26): the pins the
    placement satisfied, "chip.pin" -> [x, y, the capacitors' side, on a via]; only these get copper, and the capacitors'
    side comes from it.  Without it (an older placement) the 1.9 mm test below stands: it had laid stubs and vias to
    capacitors placed as near as they fit, through U103's pins and paddle (refused in every planned build)."""
    try:
        import p26
    except ImportError:
        return []
    if done is None:
        done = _p26_done()
    cu = []
    for (chip, num), caps in p26.PINS.items():
        try:
            p = pin(chip, num)
            ep = pin(chip, "EP")
            pads = [(pin(c, "1"), pin(c, "2")) for c in caps[:2]]
        except KeyError:
            continue
        net = None
        (r0, g0), (r1, g1) = pads
        key = "%s.%s" % (chip, num)
        if done is not None and key not in done:
            continue                                         # not stood at the pin (the placement's report says so)
        if done is None and ((r0[0] - p[0]) ** 2 + (r0[1] - p[1]) ** 2) ** 0.5 > 1.9:
            continue
        net = p26.RAIL[(chip, num)]
        bottom = chip in P26_BOTTOM
        if done is not None:
            flip = bottom and done[key][2] == "F"
        else:
            flip = bottom and _p26_sides().get(caps[0]) == "F"   # (layout agent 3: U1403.12's on the top, over a via)
        cl = 0 if flip else 2                                # the capacitors' layer
        if bottom and not flip:
            cu.append(("track", net, 2, [p, r0], P26_W))
        else:
            cu.append(("track", net, 2 if flip else 0, [p, r0], P26_W))
            cu.append(("via", net, r0))
        if ((r1[0] - r0[0]) ** 2 + (r1[1] - r0[1]) ** 2) ** 0.5 < 1.3:
            cu.append(("track", net, cl, [r0, r1], P26_W))
        d = lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
        big = chip == "U102"
        grid = [(ep[0] + i * 0.8, ep[1] + j * 0.8) for i in range(-2, 3) for j in range(-2, 3)] if big else [ep]
        if not bottom and d(ep, g0) < d(ep, r0):            # standing inward: both grounds to the paddle's vias
            for g in (g0, g1):
                q = min(grid, key=lambda q: d(q, g))
                cu.append(("track", "GND", 2, [g, q], P26_W))
        else:
            cu.append(("via", "GND", g0))
            if d(g0, g1) < 1.3:
                cu.append(("track", "GND", cl, [g0, g1], P26_W))
            else:
                cu.append(("via", "GND", g1))
    return cu


def _p26_done():
    """The placement JSON's "p26" (gen/place_rf.p26's record), or None when it has none."""
    import json, os
    path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "build", "placement.json")
    try:
        return json.load(open(path)).get("p26")
    except (OSError, ValueError):
        return None


def _p26_sides():
    """Each placed part's side from the placement's JSON (as return_vias reads it), for p26_copper."""
    import json, os
    path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "build", "placement.json")
    try:
        return {r: v[3] for r, v in json.load(open(path))["place"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def keepouts(parts, cu, side_pad=0.12):
    """Boxes (x0, y0, x1, y1, layers) the placer keeps parts' courtyards out of: every planned via (both sides) and every
    planned top-layer track (top side) that does not end on the part's own pads."""
    out = []
    for c in cu:
        if c[0] == "via":
            x, y = c[2]
            out.append((x - 0.3, y - 0.3, x + 0.3, y + 0.3, "FB"))
        elif c[2] == 0:
            pts, w = c[3], c[4]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                h = w / 2 + side_pad
                out.append((min(x0, x1) - h, min(y0, y1) - h, max(x0, x1) + h, max(y0, y1) + h, "F"))
    return out
