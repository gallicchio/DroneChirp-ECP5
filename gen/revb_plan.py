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
import stack as _ST   # (Layout agent 10, 2026-11-27, P31: 8 layers, In2 between In1 and In3 planes: 0.17 mm, the 2D solve)
W_RF_IN2 = _ST.W_IN2_50   # 6 layers 0.22 mm: DroneChirp-ECP5 (JLC06161H-7628, 2026-11-25): 50 ohm on In2, 0.4 mm below In1 and 0.2028 mm above In3's
#                   ground fill (IPC-2141 asymmetric stripline, er 4.4; the board agent).  The pod's 0.29 used B.Cu at 0.21 mm
#                   as the lower reference and comes out at 41-45 ohm in this stack.  Every RF segment laid on In2 here
W_SUP = 0.2       # an LNA's supply
W_GND = 0.25      # a ground pad to its via
W_CLK = 0.2       # the sampler clocks' legs (the ADCLK944's and NB7V52M's pins are 0.25 wide at 0.5 mm pitch)


def _p30_on():
    import os
    return os.environ.get("DRONECHIRP_P30", "1") == "1"


# P30 (Layout agent 7, P30 helper, 2026-11-26; docs/SIMULATION_PLAN.md 5, docs/PARITY.md P30: S2g's walled EM, variant
# b, 101.5 dB against 95 needed): each chain's input (G?_N1) and output (G?_D) run on F.Cu inside their cans and cross a
# can wall only through a short In2 tunnel (via, ~1.6 mm of In2 under the ring, via) with a GND via either side of it on
# the ring, out of the clip pads; beyond the walls both stay on F.Cu, so no In2 leg longer than a tunnel is left to fence.
# (S2g's a+b run, 100.7 dB, the same as b alone: with the ends on F.Cu, fences on leftover In2 buy nothing and are
# optional, so none are planned; the tunnels' flanking GND vias stay required.  SIMULATION_PLAN.md 5.)
# DRONECHIRP_P30=0 lays the old crossings (the In2 legs routes.p30_reserve keeps room round).
P30 = _p30_on()
P30_TUNNEL = 1.6                         # mm, via to via (S2g's model)
P30_FLANK = 0.65                         # mm, each flanking GND via off the tunnel's centre line (on the wall line)
P30_RET = 0.85                           # mm, a tunnel via's own return via off it (the flanks stand ~1.03 mm off)
# the input tunnels (lane 0's frame, the outer entry): under the west wall (x 20.5, its ring 20.2-20.8) between vias at
# x 19.7 and 21.3 (each 0.275 mm off the ring), 2.15 mm north of the chain's axis: the wall clip SH715 (SH816) is centred
# on the axis, 2.3 mm long, so a tunnel there would put both flanks in its pad.  North in lane 0 (its jack is higher),
# and so south in lane 1 (pr: the input can's chips are lane 0's turned 180 degrees): 33.65 and 37.95.
P30_IN_X = (19.7, 21.3)
P30_IN_DY = -2.15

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
    if P30 and (lane, k) == (0, 3):
        # (Layout agent 7, P30 helper, 2026-11-26; the pod's fix, Pod fix agent 4) G0_D runs on F.Cu down the output
        # can's east side at x 34.6, 1.0 mm east of LNA4's (U705's) pins (front_end), where VCC's supply had gone out to
        # +a 0.95 (x 34.55) and the clip SH726 (x from 34.9) left no room east of it.  VCC (pin 2) now turns down at
        # +a 0.625, 0.15 mm wide; PON (pin 6) steps 0.15 mm toward -a before it drops; the ground pin's (pin 1's) via
        # stands between them, 0.175 mm from each and from the rail.  Both supply pins stay on G0_V3 (S2g's model fed
        # the rail from PON alone and left VCC open).  Lane 1's output leaves its LNA4 on the other side: unchanged.
        t("GND", [P(0.2, 0.4), P(0.15, 1.25)], 0.2); v("GND", P(0.15, 1.25))
        t(V, [P(0.2, 0.0), P(0.625, 0.0), P(0.625, 1.75)], 0.15)
        t(V, [P(0.625, 1.75), P(-3.2, 1.75)], W_SUP)
        t(V, [P(-0.2, 0.4), P(-0.35, 0.55), P(-0.35, 1.75)], W_SUP)
    else:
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
    if P30 and ENTRY[lane] == "outer":
        # (Layout agent 7, P30 helper, 2026-11-26) F.Cu from the 33 pF (50 ohm, W_RF) to a via 0.8 mm outside the outer
        # wall, the 1.6 mm In2 tunnel under it (P30_IN_X) 2.15 mm off the chain's axis, clear of the wall's clip (lane 0
        # north of it, lane 1 south: P30_IN_DY), a GND via either side of the tunnel on the ring (P30_FLANK) and each
        # tunnel via's own return via on the side away from the clip; inside, F.Cu (W) round to the first SAW's IN along
        # its axis, 0.2 mm clear of the SAW's ground vias.  The old crossing (below) ran 2.55 mm of In2 through the clip.
        xo, xi = P30_IN_X
        yt = yc0 + P30_IN_DY if lane == 0 else yc0 - P30_IN_DY          # the tunnel's board y
        sr = -1.0 if lane == 0 else 1.0                                 # away from the clip
        x0 = jx + 7.3
        if abs(jy - yt) <= xo - 0.3 - x0:
            way = [(x0, jy), (x0 + abs(jy - yt), yt)]
        else:                                          # lane 1: up beside the can, then in
            sg = 1.0 if yt > jy else -1.0
            way = [(x0, jy), (x0 + 3.1, jy + sg * 3.1), (x0 + 3.1, yt - sg * 1.8), (x0 + 4.9, yt)]
        t(N1, [mx(p, lane) for p in [(jx + 6.74, jy)] + way + [(xo, yt)]], W_RF)
        ov, iv = mx((xo, yt), lane), mx((xi, yt), lane)
        v(N1, ov); v("GND", mx((xo, yt + sr * P30_RET), lane))
        t(N1, [ov, iv], W_RF_IN2, layer=1)
        v(N1, iv); v("GND", mx((xi, yt + sr * P30_RET), lane))
        xw = (xo + xi) / 2                                              # the wall line
        v("GND", mx((xw, yt - P30_FLANK), lane)); v("GND", mx((xw, yt + P30_FLANK), lane))
        yd = yc0 + P30_IN_DY                                            # lane 0's frame inside the can (pr for lane 1)
        t(N1, [pr(p, lane, yc0) for p in [(xi, yd), (xi + 0.45, yd + 0.45), (xi + 0.45, yc0 - 0.55), (xi + 1.0, yc0)]] +
          [(saw0[0] + (-0.4 if lane == 0 else 0.4), saw0[1])], W)
    elif ENTRY[lane] == "outer":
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
    if P30:
        # (Layout agent 7, P30 helper, 2026-11-26) on F.Cu (W) inside the can to a via 0.7 mm inside its bottom wall
        # (ring 52.1-52.7), the In2 tunnel under the wall to a via outside it, a GND via either side of the tunnel on the
        # ring, and the outer via's own return via; sampler_d goes on from the outer via on F.Cu.  Lane 0 down the can's
        # east side 1.0 mm east of LNA4's pins (stage(): VCC turned in), 1.6 mm straight, its west flank at x 33.95
        # clear of the clip SH724 (to x 33.65).  Lane 1 straight down from the 33 pF, then to a via at x 45.4 and the
        # same straight 1.6 mm tunnel under the bottom wall (the pod's lane 1).  x 45.4 is the one place a straight crossing
        # fits: the inner via clears the west ring (to x 44.8) from x 45.19, and the east flank clears the clip SH823
        # (from x 46.35) up to x 45.475.  (p30a's 1.89 mm diagonal under the SW corner, to keep G0_MUX_P's branch to
        # R717.1 on F.Cu, gave S2g 98.5 dB against lane 0's 117.7; R717 now stands on its line by U711, mux_bias.)
        # The outer via's return via goes east of it, 0.155 mm clear of SH823; and (S2h on p30b: 96.3 dB, 2.2 below
        # p30a, from the copper round the exit) two GND vias west of the exit as p30a had, 0.73 and 0.79 mm off G1_D's
        # corner, with every foreign via kept about 1.5 mm or more off G1_D's run (p30_escapes).
        dpad = pr((33.8, 44.52), lane, yc1)
        if lane == 0:
            vi, vo = (34.6, 51.7), (34.6, 51.7 + P30_TUNNEL)
            t(D, [dpad, (vi[0], dpad[1]), vi], W)
            flanks, rets = [(vi[0] - P30_FLANK, 52.4), (vi[0] + P30_FLANK, 52.4)], [(vo[0] + P30_RET, vo[1])]
        else:
            vi, vo = (45.4, 51.7), (45.4, 51.7 + P30_TUNNEL)
            t(D, [dpad, (dpad[0], 50.8), vi], W)
            flanks, rets = [(vi[0] - P30_FLANK, 52.4), (vi[0] + P30_FLANK, 52.4)], [(46.2, 53.35), (43.95, 53.0),
                                                                                    (43.85, 53.75)]
        v(D, vi)
        t(D, [vi, vo], W_RF_IN2, layer=1)
        v(D, vo)
        for f in flanks + rets:
            v("GND", f)
        v("GND", (34.6, 43.25) if lane == 0 else (47.0, 51.4))
        return parts, cu, vo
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
    if _ST.L8:                                   # (Layout agent 10: a 0.3/0.15 via, the only size that fits there)
        cu.append(("via", "GND", vv0["Q2_GND"], SMALL_VIA))   # (DRONECHIRP_SVIA; was (0.3, 0.15))
    else:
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
SMALL_VIA = tuple(float(v) for v in __import__("os").environ.get("DRONECHIRP_SVIA", "0.3,0.15").split(","))   # gen/routing.SMALL_VIA (DRONECHIRP_SVIA): a planned via's optional size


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
    if _ST.L8:
        # (Layout agent 10, 2026-11-27) on 8 layers an F-In2 fast via (Q2/Q2_N: F+In2+B) is holed on In1 and every layer
        # it does not join (gen/antipads.rule8: 0.8 mm, In6 0.9; floors 0.7, In6 0.8), so its ground via stands 0.85 mm or
        # more from both vias and within 1.0 mm of each.  At 0.80 from N's (the 6-layer spot) N's In6 hole fell to 0.75;
        # on the bisector (41.97, 65.18) it met C126.1 and N's F escape (la10_p8).  An exact search of la10_p8's copper
        # (build/la10/tools/via_spots.py) finds room only for a 0.3/0.15 via: here, 0.886 mm from N's, 0.968 from P's
        out["Q2_GND"] = (round(out["Q2"][0] - 0.33, 3), round(out["Q2_N"][1] + 0.42, 3))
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
    # (Layout agent 7, clock-column helper, 2026-11-27) keyed on the placement: where it stands the pull-up 1.0 mm from
    # its block, centre to centre (build/pl_tap8.json, build/la7/clock/make_pl_tap8.py), the plan's branch goes there
    # (1.15 / 1.20 mm had been routes.branch_rule's "BRANCH OVER 1.0 MM" on R1417.2 / R1418.2, P27 / S2h); any other
    # placement keeps the old spots
    for k, ref, x1 in (("Q_PU", "R1417", q[0] + 1.45), ("QB_PU", "R1418", qb[0] - 1.25)):
        try:
            if abs(pin(ref, "2")[0] - x1) < 0.02:
                out[k] = (x1, out[k][1])
        except KeyError:
            pass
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
    if P30:
        # (Layout agent 7, P30 helper, 2026-11-26) exit_ is the tunnel's outer via (front_end): on F.Cu (50 ohm, W_RF)
        # to a corner on D's axis west of the pin, then into D along it (W); no In2 here, so no In2 band (routes.
        # p30_reserve) round the sampler's west pins.  Lane 0: west along y 53.3, 0.155 mm under the clip SH724 and
        # 0.39 above R712, then down 1.19 mm west of D (0.26 mm more than the old via's line, so U710.1's VT and
        # R712.1 keep room for a 0.3 mm via beside their pads); lane 1: west along y 53.3, then down the lane between
        # R810 and R812 (R717 stood there in pl_tap6; pl_tap6b stands it by U711, mux_bias), 0.93 mm west of D.
        # R?13's and R?19's G?_D pads (west of the line)
        # join it as they joined the via's line.  The ground via g stays (the D-bar line's).
        xc = x - (1.194 if lane == 0 else 0.924)
        pts = [exit_, (xc + 0.3, exit_[1]), (xc, exit_[1] + 0.3), (xc, y)]
        if lane == 1 and vt_plan(1):
            # (Layout agent 8's P30 VT helper, 2026-11-27; SIMULATION_PLAN.md 5, the P30 addition: VT on F.Cu) lane 1's
            # run goes on past R810's old spot: down 0.7 mm, 45 degrees west onto R819's and R813's G1_D pads (line
            # pads, x - 1.94: their 0.9 mm branches gone), down them and back east into D along its axis, so the VT
            # island beside pin 1 (R810, C829, the VT via p30_vt lays) stands east of it; vt_plan keys it
            xr, y13 = x - 1.94, y - D_ROW_NORTH[lane][0]
            pts = [exit_, (xc + 0.3, exit_[1]), (xc, exit_[1] + 0.3), (xc, exit_[1] + 1.0),
                   (xr, exit_[1] + 1.0 + (xc - xr)), (xr, y - 1.0), (xr, y13 - 0.25), (xr + 0.3, y), (xc, y)]
        if lane == 0 and vt_plan0b():
            # (Layout agent 8's P30 VT helper, round 3, option (a)) lane 0's run on west along y 53.3 past its old corner,
            # down R719's and R713's G0_D pads (line pads; pl_tap11 stands both 0.1 mm west, x - 2.04, clear of C729's
            # courtyard; R713's on D's row) and east into D, so pin 1's pocket holds C729 and the VT via p30_vt lays (1.5 mm
            # off the line); vt_plan0b keys it
            xr = x - 2.04
            pts = [exit_, (xr + 0.3, exit_[1]), (xr, exit_[1] + 0.3), (xr, y - 1.0), (xr, y), (xc, y)]
        cu.append(("track", "G%d_D" % lane, 0, pts, W_RF))
        cu.append(("track", "G%d_D" % lane, 0, [(xc, y), d_pin], W))
        cu.append(("via", "GND", g))
        cu.append(("track", "G%d_DB" % lane, 0, db, W_CLK))
        return cu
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
    if P30:
        cu += p30_escapes(pin)
    if MUX_BIAS:
        cu += mux_bias(pin)
    return cu


# (Layout agent 7, P30 helper, 2026-11-26; the coordinator, from S2h's land model of p30b) each RX mux's A0 pair (G?_MUX_P
# / N, DCU0 RX0 / RX1 at 5 Gb/s) and its two 1 k bias resistors R?17 / R?18 (the HD3SS3212's RBIAS to ground): a bias
# pad off the line on a branch resonates (p30b's 3.6 mm branch to R717.1 with two vias: -1.9 dB at 6 GHz against the
# land spec's -20, a stub near 6.5 GHz, channel A's loopback eye 137.5 -> 75 ps; the old 2.4 mm F.Cu branch -11.4 dB; a
# plain branch of 1.0 mm -20.2 dB, of 0.6 mm -24.8 dB).  So each leg leaves its pin straight north on F.Cu (planned, the
# pins' 0.5 mm pitch) past its resistor, whose line pad's edge is on the line (P27's tap rule), P's resistor outside P
# and N's outside N at the same height (the legs stay alike), and the pair router goes on from the legs' ends.  The
# resistors stand there in build/pl_tap6b.json (build/la7/p30/make_pl_tap6b.py from pl_tap6); a lane whose resistors
# are elsewhere gets no legs (pl_tap6: its R718 stood on P's way north).  DRONECHIRP_MUX_BIAS=0 lays none.
MUX_BIAS = (lambda: __import__("os").environ.get("DRONECHIRP_MUX_BIAS", "1") == "1")()
MUX_LEG_W = 0.2                          # routes.BB_W, the pair's width
MUX_LEG_END = {0: 49.6, 1: 55.3}         # board y where each lane's planned legs end (the router takes them on)


def mux_bias(pin):
    """The planned starts of the RX muxes' A0 pairs with their bias pads on them (MUX_BIAS above).  Returns the copper."""
    cu = []
    for lane in (0, 1):
        u = "U%d11" % (7 + lane)
        try:
            legs = [(pin(u, n), pin_net(u, n)) for n in ("4", "3")]          # west, east
        except KeyError:
            continue
        rs = {}
        for r in ("R%d17" % (7 + lane), "R%d18" % (7 + lane)):
            try:
                rs[pin_net(r, "1")] = pin(r, "1")
            except KeyError:
                pass
        good = True
        for k, (p, net) in enumerate(legs):
            q = rs.get(net)
            want = p[0] + (-0.27 if k == 0 else 0.27)                       # the pad's inner edge on the line's centre
            if q is None or abs(q[0] - want) > 0.03 or not (MUX_LEG_END[lane] + 0.35 < q[1] < p[1] - 0.6):
                good = False
        if not good:
            continue
        for p, net in legs:
            cu.append(("track", net, 0, [p, (p[0], MUX_LEG_END[lane])], MUX_LEG_W))
            # a tie from the line into its resistor's pad centre, inside the pad's own copper (no stub): the router's
            # model joins a pad only where a track ends inside it, and p30c's local nets re-joined each pad to its leg
            q = rs[net]
            cu.append(("track", net, 0, [(p[0], q[1]), q], MUX_LEG_W))
    return cu


def p30_escapes(pin):
    """(Layout agent 7, P30 helper, 2026-11-26) the pads that G?_D's F.Cu run beyond the can (front_end, sampler_d) closes
    in on F.Cu, each given a planned way out (the walled-nets helper found G1_VT walled at R810.2 in every build since
    the P30 plan).  The router joins each end; a pad whose net is not the expected one in the netlist is skipped.
      lane 1: (p30b's B.Cu hop for G0_MUX_P's branch to R717.1 is gone: R717 now stands on its line by U711, mux_bias,
        and S2h found the 3.6 mm branch failing the land spec); R810.2 (G1_VT) west of G1_D, north past U711's pin 20 to
        a 0.3 mm via 1.52 mm west of G1_D's line, In3 under it at y 54.85 (1.55 mm south of the tunnel's outer via) to
        a 0.3 mm via beside R811.1 (G1_VT), 2.3 mm east of the line, and into that pad: S2h on p30b (96.3 dB, 2.2 below
        p30a) found p30b's two vias here (0.7 and 1.2 mm off the line) and R717's hop costing lane 1's isolation, so
        every foreign via stays about 1.5 mm or more off G1_D's run; U810.1 (G1_VT) is left to the router (its only via
        spot is in the pocket by the pin, as p30a's (45.7, 57.0)), and R812.1 (+2V5_SMP; p30b's planned via stood 1.23
        mm off the line) too, its north side open now that R717 stands by U711;
      lane 0: U710.1 (G0_VT) between G0_D's line and the chip, north to a 0.3 mm via in that pocket (its F.Cu way east
        to pins 13/14 is cut by G0_RB's stub from pin 15 to R712.2); R712.1 (+2V5_SMP), under G0_D's run along y 53.3
        and east of its drop, west to a via in the same pocket (the router's had stood at (32.3, 53.5), now G0_D's).
    pin(ref, num) -> (x, y).  Returns the copper."""
    cu = []

    def ok(ref, num, net):
        try:
            p = pin(ref, num)
        except KeyError:
            return None
        return p if pin_net(ref, num) in (net, None) else None
    r, k = ok("R810", "2", "G1_VT"), ok("R811", "1", "G1_VT")
    if r and k and not vt_plan(1):            # (P30 VT helper: under vt_plan, p30_vt lays G1_VT instead)
        w = (r[0] - 0.9, r[1] - 2.56)           # (43.10, 53.85): 0.23 mm north of U711.1's pad, 1.54 from G1_D's line
        e = (k[0] - 0.44, k[1] - 0.15)          # (46.95, 54.35): beside R811.1, 2.33 east of the line
        cu.append(("track", "G1_VT", 0, [r, (r[0] - 0.6, r[1]), (r[0] - 0.6, r[1] - 2.31), w], W_CLK))
        cu.append(("via", "G1_VT", w, SMALL_VIA))
        cu.append(("track", "G1_VT", 3, [w, (w[0] + 0.5, w[1] + 0.5), (w[0] + 1.0, e[1] + 0.5), (e[0] - 0.5, e[1] + 0.5),
                                         e], W_CLK))
        cu.append(("via", "G1_VT", e, SMALL_VIA))
        cu.append(("track", "G1_VT", 0, [e, k], W_CLK))
    u = ok("U710", "1", "G0_VT")
    if u and not vt_plan0b():                 # (P30 VT helper, round 3: under vt_plan0b, p30_vt lays lane 0's VT)
        q = (u[0] - 0.644, u[1] - 1.0)                                # (32.50, 55.25)
        cu.append(("track", "G0_VT", 0, [u, (q[0], u[1]), q], 0.15))
        cu.append(("via", "G0_VT", q, SMALL_VIA))
    r = ok("R712", "1", "+2V5_SMP")
    if r and not vt_plan0b():
        q = (r[0] - 0.59, r[1])                                       # (32.50, 54.15)
        cu.append(("track", "+2V5_SMP", 0, [r, q], W_CLK))
        cu.append(("via", "+2V5_SMP", q))
    return cu + p30_vt(pin)


# (Layout agent 8's P30 VT helper, 2026-11-27; docs/SIMULATION_PLAN.md 5, the P30 addition, from S2h's lane-1 field maps
# on p30c: G1_VT's In2/In3 escapes, 9.6 mm and 5 vias, were the strongest inner-layer source, 96.7 dB against lane 0's
# 117.5) the sampler's VT is part of the chain's output (the NB7V52M terminates D, D-bar and CLK in 50 ohm to it): on
# F.Cu, a 100 pF within 1 mm of the VT pins, and any hop with a 100 pF at its device-side via.  The six VT pins stand on
# three sides of the chip, and three F.Cu islands are all the top layer allows: D and D-bar (pins 2, 3, their lines west
# to the injection and the TP) wall pin 4 off from pin 1, the CLK pair (pins 6, 7, their blocks south) walls pins 4/5
# off from pin 8, and Q / Q-bar (pins 10, 11, east) wall pin 8 off from pins 13/14.  So, keyed on rp9's capacitors and
# pl_tap9's spots (vt_plan; any other netlist or placement lays as before):
#   A (pins 1, 13, 14, R810, R811, C822, C829): top layer only.  G1_D's run steps west onto R819/R813's pads
#     (sampler_d), R810 stands east of it with R812 upright over pin 15, and VT runs from pin 1 up to R810's VT pad, east
#     between R812's pads (RB inside the loop, R812's +2V5_SMP pad outside it on one rail via with R810's, 1.6 mm off
#     G1_D's tunnel via) into C822, which pins 13 and 14 join, and on to R811.  C829 (100 pF) stands 0.97 mm from pin 1
#     with the island's one via beside its VT pad (1.4 mm from G1_D's stub into pin 2, 1.6 from its run).
#   B (pins 4, 5) and C (pin 8, its 100 pF C839 0.47 mm off it): a via each (B's is the dense-areas helper's spot
#     under pin 5), joined to each other and to A's via on B.Cu, under In4's solid ground: no inner leg, nothing to fence.
#   G1_VT: 3 vias (was 5), 0 mm of In2/In3 (was 9.6), about 7.7 mm of B.Cu.
# Lane 0: C729 (100 pF) on pins 13/14 (0.47 mm), its ground via east; the rest of G0_VT stays the router's.
# DRONECHIRP_P30_VT=0 turns it off.
VT_PLACE = {1: {"R810": (45.65, 55.5), "R812": (46.65, 55.5), "C822": (48.05, 55.75), "R811": (48.1, 54.5),
                "C829": (44.7, 56.0), "C839": (48.65, 61.3)},
            0: {"C729": (35.6, 54.35)}}
VT_CAPS = {1: ("C829", "C839"), 0: ("C729",)}
_VT_ON = {}


def vt_plan(lane):
    """True where the P30 VT plan applies to `lane`: its 100 pF capacitors in the netlist the build reads (rp9 on), on
    G?_VT and ground, and every part of the plan at its VT_PLACE spot in the placement's JSON (pl_tap9 on)."""
    if lane not in _VT_ON:
        import json, os
        path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
            __file__))), "hardware", "placement.json")
        try:
            place = json.load(open(path))["place"]
        except (OSError, ValueError, KeyError):
            place = {}
        _VT_ON[lane] = (os.environ.get("DRONECHIRP_P30_VT", "1") == "1" and
                        all(pin_net(c, "1") == "G%d_VT" % lane and pin_net(c, "2") == "GND" for c in VT_CAPS[lane]) and
                        all(r in place and abs(place[r][0] - x) < 0.02 and abs(place[r][1] - y) < 0.02
                            for r, (x, y) in VT_PLACE[lane].items()))
    return _VT_ON[lane]


# (Layout agent 8's P30 VT helper, round 3; the coordinator's option (a) for lane 0) lane 0's VT, as lane 1's where its
# geometry allows.  G0_D's tunnel leaves straight north of U710, so the strip over the pins is 1.27 mm deep and R712
# cannot stand over pin 15 as R812 does: R712 goes to B.Cu, RB (pin 15) hops on a 0.3 mm via 0.28 mm past the pin's tip
# (R-bar sees only R712's 1 k to +2V5_SMP: pin 16, VTR-bar, is not connected), and its +2V5_SMP pad joins C720.1.  Then:
#   A (pins 1, 13, 14, C729, R711, C722, R710): top layer.  G0_D steps west onto R719/R713's pads (sampler_d), C729
#     (100 pF) stands 0.42 mm from pin 1, VT rises from pin 1 past the island's via (1.4 mm from G0_D) into R711 (west
#     pocket), runs east along y 54.15 (0.85 mm from G0_D's run along y 53.3) to pins 14 and 13, and on along y 54.55
#     through C722 into R710 (both upright between U710's and U711's courtyards; R710's +2V5_SMP pad on its own via).
#   B (pins 4, 5): a via west of pin 4; C (pin 8): clocks()' planned via past the pins' corner.  The +3V3_DLY power hop
#     runs on B.Cu under U710's west pins, so A's and B's vias stand west of it and link on B.Cu there; B's link to C
#     passes south of the hop's via, between it and C1440 (0.25 mm south in pl_tap11), and east between C1442 and C1444.
# (round 4, layout agent 8's call (i), pl_tap12) R712 stood on the +3V3_DLY power hop's B.Cu diagonal under U710 in p30g
# (the hop re-routed and Net-(U104-OUT2_N) fell into pieces); pl_tap12 stands it west of the hop, RB still on its pin-15
# hop, and its +2V5_SMP pad goes down a via 1.7 mm from G0_D into In3 and across to R710's rail via (a DC rail beyond the
# 1 k); C722's ground shares the tunnel's return via.  Either R712 spot keys the plan (VT_R712)
# (each item of the round-4 layout keeps 0.3 mm or more off the hop's 0.6 mm line: RB's via 0.15 mm west, C1440 0.05 mm
# further south so B's link passes the hop's via 0.3 mm clear)
VT_PLACE0B = {"C729": (32.0, 55.6), "R711": (32.6, 54.15), "C722": (36.21, 54.05), "R710": (37.15, 54.05),
              "R719": (30.594, 55.75), "R713": (30.594, 56.75)}
VT_R712 = {"east": {"R712": (35.3, 54.7), "C1440": (32.95, 60.99)},
           "west": {"R712": (33.6, 54.55), "C1440": (32.95, 61.04), "C1444": (34.4, 60.74)}}
_VT_ON0B = []


def vt_plan0b():
    """True where lane 0's round-3 VT plan applies: C729 in the netlist (rp9 on) and every part at its VT_PLACE0B spot
    in the placement's JSON (pl_tap11 on)."""
    if not _VT_ON0B:
        import json, os
        path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
            __file__))), "hardware", "placement.json")
        try:
            place = json.load(open(path))["place"]
        except (OSError, ValueError, KeyError):
            place = {}
        at = lambda r, x, y: r in place and abs(place[r][0] - x) < 0.02 and abs(place[r][1] - y) < 0.02  # noqa: E731
        # (Layout agent 11, 2026-12-01) C1440 / C1444 are only what the plan's B.Cu link was threaded past (U1406's and
        # U1407's decouplers).  When they have left the area with their chips (review B3: the ADC and the Vtune
        # follower out from under the fan-outs), the link has more room, not less: gone counts as in place.
        gone = lambda r: r in place and r.startswith("C14") and (abs(place[r][0] - 33.5) > 6.0 or abs(place[r][1] - 59.5) > 6.0)  # noqa: E731
        r712 = [k for k, spots in VT_R712.items() if all(at(r, x, y) or gone(r) for r, (x, y) in spots.items())]
        _VT_ON0B.append(r712[0] if (os.environ.get("DRONECHIRP_P30_VT", "1") == "1" and r712 and
                                    pin_net("C729", "1") == "G0_VT" and pin_net("C729", "2") == "GND" and
                                    all(at(r, x, y) for r, (x, y) in VT_PLACE0B.items())) else "")
    return _VT_ON0B[0]


def _vt_opts():
    """The placement JSON's "p30_vt" record (options of the P30 VT plan a later placement adds), or {}."""
    import json, os
    path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "hardware", "placement.json")
    try:
        return json.load(open(path)).get("p30_vt") or {}
    except (OSError, ValueError):
        return {}


def p30_vt(pin):
    """The P30 VT plan's copper (above), where vt_plan keys it.  pin(ref, num) -> (x, y).  Returns the copper."""
    cu = []

    def t(net, layer, pts, w):
        cu.append(("track", net, layer, pts, w))

    def v(net, p, size=None):
        cu.append(("via", net, p) + ((size,) if size else ()))
    if vt_plan(1):
        p1, p4, p5, p8, p13, p14, p15 = (pin("U810", n) for n in ("1", "4", "5", "8", "13", "14", "15"))
        r10v, r10p, r12b, r12p = pin("R810", "2"), pin("R810", "1"), pin("R812", "2"), pin("R812", "1")
        c22v, c22g, r11v, r11g = pin("C822", "1"), pin("C822", "2"), pin("R811", "1"), pin("R811", "2")
        c29v, c29g, c39v, c39g = pin("C829", "1"), pin("C829", "2"), pin("C839", "1"), pin("C839", "2")
        va = (p1[0] - 0.344, p1[1] - 0.9)          # (45.20, 56.95): A's via, beside C829's VT pad
        vb = (p5[0] - 0.05, p5[1] + 0.904)         # (46.20, 60.96): B's, routes.DENSE_ESC's spot under pin 5
        vc = (p8[0] + 0.25, p8[1] + 1.194)         # (48.00, 61.25): C's, beside C839's VT pad
        # A: pin 1 -> its via -> C829; the via -> R810; R810 -> between R812's pads -> C822 <- pins 13, 14; C822 -> R811
        t("G1_VT", 0, [(p1[0] - 0.194, p1[1]), va, (c29v[0] + 0.15, c29v[1] + 0.12)], W_CLK)
        t("G1_VT", 0, [va, (r10v[0] - 0.15, r10v[1] + 0.19)], W_CLK)
        t("G1_VT", 0, [(r10v[0] + 0.2, r10v[1] - 0.16), (r12b[0] - 0.45, r12b[1] - 0.51),
                       (c22v[0] - 0.17, r12b[1] - 0.51)], 0.15)
        t("G1_VT", 0, [(p13[0], p13[1] - 0.35), (p13[0], c22v[1] + 0.15)], 0.15)
        t("G1_VT", 0, [(p14[0], p14[1] - 0.35), (p14[0], p14[1] - 0.644), (p14[0] + 0.2, p14[1] - 0.844),
                       (p14[0] + 0.2, c22v[1] + 0.15)], 0.15)
        t("G1_VT", 0, [(c22v[0] + 0.01, c22v[1] - 0.25), (r11v[0] - 0.01, r11v[1] + 0.2)], W_CLK)
        t("G1_RB", 0, [(p15[0], p15[1] - 0.35), (r12b[0] + 0.05, r12b[1] + 0.09)], 0.15)
        t("+2V5_SMP", 0, [r10p, r12p, (r12p[0], r12p[1] - 0.64)], W_GND)
        v("+2V5_SMP", (r12p[0], r12p[1] - 0.64))
        # the capacitors' and R811's ground vias
        t("GND", 0, [c29g, (c29g[0] + 0.15, c29g[1] - 0.57)], W_GND)
        v("GND", (c29g[0] + 0.15, c29g[1] - 0.57))
        t("GND", 0, [c22g, r11g, (r11g[0], r11g[1] - 0.65)], W_GND)
        v("GND", (r11g[0], r11g[1] - 0.65))
        # C839's ground via south of its pad (pl_tap9), or east of it where the placement's "p30_vt" record says so
        # (pl_tap10): the south one stood by U1405's DCLK fan-out on the bottom and moved it (p30e: C134.1's +3V3_RF join)
        g39 = (c39g[0] + 0.6, c39g[1]) if _vt_opts().get("c839_gnd") == "east" else (c39g[0], c39g[1] + 0.57)
        t("GND", 0, [c39g, g39], W_GND)
        v("GND", g39)
        # B: pin 4 -> pin 5 -> its via; C: pin 8 -> C839 <- its via
        t("G1_VT", 0, [(p4[0] + 0.256, p4[1]), (p4[0] + 0.256, p4[1] + 0.25), (p5[0] - 0.05, p5[1] - 0.056)], 0.15)
        t("G1_VT", 0, [(p5[0], p5[1] + 0.344), vb], 0.15)
        t("G1_VT", 0, [(p8[0], p8[1] + 0.344), (p8[0], c39v[1]), (c39v[0] - 0.25, c39v[1])], W_CLK)
        t("G1_VT", 0, [vc, (c39v[0] - 0.25, c39v[1] + 0.08)], W_CLK)
        for p in (va, vb, vc):
            v("G1_VT", p, SMALL_VIA)
        # the links on B.Cu (clear of U1405's +3V3_RF pins south of them): B's via north between R1431 and C1435, west
        # under C1437's pads and up west of C1437 to A's; C's north between C1435 and C1475 into it
        t("G1_VT", 2, [vb, (vb[0], p4[1] - 0.1), (va[0] - 0.25, p4[1] - 0.1), (va[0] - 0.25, va[1] + 0.25), va], 0.15)
        t("G1_VT", 2, [vc, (vc[0] - 0.1, vc[1] - 0.1), (vc[0] - 0.1, p4[1] - 0.1), (vb[0], p4[1] - 0.1)], 0.15)
    if vt_plan0b():
        p1, p4, p5, p13, p14, p15 = (pin("U710", n) for n in ("1", "4", "5", "13", "14", "15"))
        c29v, c29g, r11v, r11g = pin("C729", "1"), pin("C729", "2"), pin("R711", "1"), pin("R711", "2")
        c22v, c22g, r10p, r10v = pin("C722", "1"), pin("C722", "2"), pin("R710", "1"), pin("R710", "2")
        r12b, r12p, c20p = pin("R712", "2"), pin("R712", "1"), pin("C720", "1")
        va = (p1[0] - 0.494, p1[1] - 0.95)         # (32.65, 55.30): A's via, 1.4 mm from G0_D, beside C729's VT pad
        vb = (p4[0] - 0.544, p4[1] + 0.85)         # (32.60, 58.60): B's, west of pin 4 and of the +3V3_DLY hop
        vc = pin("U710", "8")                      # C's via is clocks()' (G0_VT, past the pins' corner)
        vc = (vc[0] + 1.1, vc[1] + 0.284)          # (36.45, 58.74), as clock_vias' "G0_VT"
        vr = (p15[0], p15[1] - 0.694)              # (34.35, 54.85): RB's hop, 0.28 mm past pin 15's tip
        if vt_plan0b() == "west":
            vr = (p15[0] - 0.15, p15[1] - 0.744)   # (34.20, 54.80): 0.33 mm clear of the +3V3_DLY hop's diagonal
        yt = r11v[1]                               # 54.15: the trunk
        t("G0_VT", 0, [(p1[0] - 0.244, p1[1]), (va[0], p1[1] - 0.15), (c29v[0] + 0.2, p1[1] - 0.15)], W_CLK)
        t("G0_VT", 0, [(va[0], p1[1] - 0.15), va, (va[0], yt + 0.3), (r11v[0] - 0.16, yt)], W_CLK)
        t("G0_VT", 0, [(r11v[0] + 0.19, yt), (p13[0], yt), (p13[0] + 0.4, c22v[1] + 0.02), (c22v[0], c22v[1] + 0.02),
                       (r10v[0] - 0.15, c22v[1] + 0.02)],
          W_CLK)
        t("G0_VT", 0, [(p14[0], p14[1] - 0.35), (p14[0], yt)], 0.15)
        t("G0_VT", 0, [(p13[0], p13[1] - 0.35), (p13[0], yt)], 0.15)
        v("G0_VT", va, SMALL_VIA)
        t("G0_RB", 0, [(p15[0], p15[1] - 0.35), vr], 0.15)
        v("G0_RB", vr, SMALL_VIA)
        vr10 = (r10p[0], r10p[1] - 0.59)          # (37.15, 52.95): R710's +2V5_SMP via
        if vt_plan0b() == "west":
            vr10 = (r10p[0] + 0.15, r10p[1] - 0.59)   # (37.30, 52.95): 0.375 mm off the hop's B.Cu line at x 36.4
        t("+2V5_SMP", 0, [r10p, vr10], W_GND)
        v("+2V5_SMP", vr10)
        if vt_plan0b() == "west":
            vp = (r12p[0] + 0.26, r12p[1] + 0.5)   # (33.35, 55.05): R712's +2V5_SMP via, 1.7 mm from G0_D
            t("G0_RB", 2, [vr, (r12b[0] + 0.04, r12b[1] + 0.05)], 0.15)
            t("+2V5_SMP", 2, [(r12p[0] + 0.06, r12p[1] + 0.2), vp], W_GND)
            v("+2V5_SMP", vp, SMALL_VIA)
            t("+2V5_SMP", 3, [vp, (vp[0] + 0.6, yt + 0.15), (c22v[0] - 0.26, yt + 0.15), (vr10[0], vr10[1] + 0.3), vr10],
              W_CLK)
            t("+2V5_SMP", 2, [vr10, (vr10[0] + 0.65, vr10[1])], W_GND)      # onto the +2V5_SMP trunk's line (x 38.4)
        else:
            t("G0_RB", 2, [vr, (r12b[0] - 0.15, r12b[1])], 0.15)
            t("+2V5_SMP", 2, [(r12p[0] + 0.15, r12p[1]), (c20p[0], r12p[1]), (c20p[0], c20p[1] - 0.2)], W_GND)
        # ground: R711 and C729 share a via west of them (G0_D's side), C722 its own north
        g = (c29g[0] - 0.25, r11g[1] + 0.51)       # (31.75, 54.66)
        t("GND", 0, [(r11g[0] - 0.09, r11g[1] + 0.2), g], W_GND)
        t("GND", 0, [(c29g[0] - 0.1, c29g[1] - 0.12), g], W_GND)
        v("GND", g, SMALL_VIA)
        if vt_plan0b() == "west":                 # C722's ground on the tunnel's return via (G0_D's, front_end)
            t("GND", 0, [(c22g[0] - 0.2, c22g[1] - 0.1), (p13[0] + 0.1, c22g[1] - 0.27)], W_GND)
        else:
            t("GND", 0, [c22g, (c22g[0], c22g[1] - 0.59)], W_GND)
            v("GND", (c22g[0], c22g[1] - 0.59))
        # B: pin 4 -> pin 5, pin 4 -> its via; the links on B.Cu
        t("G0_VT", 0, [(p4[0] + 0.256, p4[1]), (p4[0] + 0.256, p4[1] + 0.3), (p5[0] - 0.05, p5[1] - 0.006)], 0.15)
        t("G0_VT", 0, [(p4[0] - 0.244, p4[1] + 0.05), (p4[0] - 0.394, p4[1] + 0.45), vb], 0.15)
        v("G0_VT", vb, SMALL_VIA)
        t("G0_VT", 2, [va, (vb[0], va[1] + 0.2), vb], 0.15)
        yl = vb[1] + (1.4 if vt_plan0b() == "west" else 1.32)           # under the hop's via: 60.00 (pl_tap12) / 59.92
        xj = vb[0] + (1.15 if vt_plan0b() == "west" else 0.95)          # (pl_tap12: C1444 0.2 mm east, the turn 0.42 mm
        t("G0_VT", 2, [vb, (vb[0], yl), (xj, yl), (xj + 0.3, vb[1] + 1.0),  # clear of the +3V3_DLY hop's via)
                       (vc[0] - 0.55, vb[1] + 1.0), vc], 0.15)
    if vt_plan(0):
        q13, q14 = pin("U710", "13"), pin("U710", "14")
        c7v, c7g = pin("C729", "1"), pin("C729", "2")
        t("G0_VT", 0, [(q13[0], q13[1] - 0.35), (c7v[0] + 0.08, c7v[1] + 0.15)], 0.15)
        t("G0_VT", 0, [(q14[0], q14[1] - 0.35), (c7v[0] - 0.12, c7v[1] + 0.15)], 0.15)
        t("GND", 0, [c7g, (c7g[0] + 0.57, c7g[1])], W_GND)
        v("GND", (c7g[0] + 0.57, c7g[1]))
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
    # (layout agent 7's dense-areas helper, 2026-11-26) G1_CK's run keeps 0.70 mm above C824.2 (0.29 mm clear of its pad,
    # as on pl_tap6, where the run is C823.2's row): pl_tap7 stands C824 0.30 mm lower, so the run drops as much past the
    # bump's east leg, and G1_VT gets a via spot under U810's pin 5 (routes.WALL_ESC; the run at 61.15 and pin 5's via
    # ring had met).  On pl_tap6 yr == a[1] and the legs are as before
    yr = max(a[1], b[1] - 0.70)
    xd = a[0] + 1.46                                          # the bump's east leg (x0 + 0.35)
    ck = [a, (p6[0], a[1]), p6] if yr - a[1] < 0.02 else [a, (xd, a[1]), (xd, yr), (p6[0], yr), p6]
    ckb = [b, (p7[0], b[1]), p7]

    def plen(pts):
        return sum(((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5 for p, q in zip(pts, pts[1:]))
    h = (plen(s1n) + plen(ckb) - plen(s1p) - plen(ck)) / 2
    if h > 0.05:
        x0 = a[0] + 1.11
        ck = [a, (x0, a[1]), (x0, a[1] - h), (x0 + 0.35, a[1] - h), (x0 + 0.35, yr), (p6[0], yr), p6]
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
    # its ground via a 0.3 / 0.15 one (SMALL_VIA: a via's optional 4th field, routes.revb_copper) in the 0.64 mm between
    # G1_DB's planned line (sampler_d, y + 1.2) and Q2's planned In2 run (clocks, U1401.12 - 0.85), 0.17 mm from each:
    # a 0.45 via there was refused on Q2's line (clk5)
    v7 = (r7g[0] + 0.384, c1[1] - 1.18)
    r8n = (d1[0] + 0.384, d1[1] + 0.9)
    r8g = (r8n[0], r8n[1] + R0402_PITCH)
    v8 = (r8g[0] - 0.9, r8g[1] + 0.33)
    parts = {"R1407": {"CLK_S1_P": r7p, "GND": r7g}, "R1408": {"CLK_S1_N": r8n, "GND": r8g}}
    cu = [("track", "CLK_S1_P", 0, [c1, r7p], W_CLK), ("track", "GND", 0, [r7g, v7], 0.2), ("via", "GND", v7, SMALL_VIA),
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
        if not LANE_CROSS:
            cu.append(("via", np_, vp2))
        cu.append(("track", nn, 0, pre_n + [(xn, y + 0.57), (x + 0.3, y + 1.37), vn], W_CLK))
        cu.append(("via", nn, vn))
        cu.append(("via", "GND", (x - 0.35, y + 1.67)))
        if not LANE_CROSS:
            cu.append(("via", "GND", ((xn + 0.65, y + 1.92) if not drop else (xn + 0.3, y + 1.52))))
    return cu


# (ECP5 layout agent 12, 2026-12-01; the coordinator: both legs of a planned pair carry the same number of vias) with
# U104's OUT0 / OUT3 laid as planned lanes on In2, the cross leaves P on In2 at V_P2's spot with no via there, and N at
# its via V_N: one via a leg at the cross, and the lane takes both on from In2 (V_P2 had brought P back up for a router
# that started on F.Cu: OUT3 4 / 3 and OUT0 5 / 4 vias a leg).  V_P2's ground via goes with it.  =0: the old cross.
LANE_CROSS = __import__("os").environ.get("DRONECHIRP_LANE_CROSS", "1") == "1"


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
        __file__))), "hardware", "placement.json")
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
        __file__))), "hardware", "placement.json")
    try:
        return json.load(open(path)).get("p26")
    except (OSError, ValueError):
        return None


def _p26_sides():
    """Each placed part's side from the placement's JSON (as return_vias reads it), for p26_copper."""
    import json, os
    path = os.environ.get("DRONECHIRP_PLACEMENT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "hardware", "placement.json")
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
