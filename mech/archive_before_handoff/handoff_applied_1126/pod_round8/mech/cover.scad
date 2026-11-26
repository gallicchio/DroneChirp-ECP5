// DroneChirp-TXR thermal cover: two printed half-shells that close over the regulated zone, top and bottom, lined with
// closed-cell foam; two zip ties in the grooves across them hold them together.  sim/thermal.py's "cover" cases assume
// it (h 4 W/m^2 K over the zone); mech/README.md "Thermal" lists where it differs.  The cover is part of what the lab
// calibration measures: fit it, with its caps in, for every calibration run as well as in flight.
//
// Round eight (the mech agent, 2026-11-26), from round seven:
//   - the roof is 11.8 mm inside (it was 7.0): the GNSS jacks J701/J801 stand 9.65 mm and their plugs' 8 mm nuts reach
//     11.12 mm on the axis at 6.5; round seven's roof stood 2.5 mm into the jacks' bodies;
//   - the end walls drop tongues through the slots' milled pieces to the board's mid-plane, so they are open only over
//     the bridges (1.0 mm over their parts), which a sponge gasket closes; round seven's stood 1 mm off the board
//     across the whole width, a 78 mm slit into the zone at each end of each shell;
//   - the bottom is 8.0 mm inside with 6 mm of foam (it was 5.0 and 3), as on DroneChirp-ECP5's cover;
//   - capped ports over the zone's test points (four MMCX on top, five under the board) and the pMCU's Tag-Connect, so
//     they can be probed and programmed with the cover on;
//   - the ledge is a 1.5 mm foot chamfered into a 1.6 mm wall (it ran the wall's whole height);
//   - drawn in the board's frame (y down the board, left-handed with z up) and mirrored in y (FRAME), so the STLs are
//     the real, right-handed shapes: round seven drew in the board's frame directly, harmless only while the cover
//     was symmetric.
//
//   python3 mech/build.py          (board.scad from the placement, the STLs, the check, the figures, the mass)

include <board.scad>

part = "both";                // "top", "bottom", "caps", "both" (to look at)
show_parts = true;

// ---- the pod's rules (round seven) ---------------------------------------------------------------------------------------
wall = 1.6;                   // printed wall
gap = 0.25;                   // clearance round the board's edge
ledge = 1.2;                  // the strip of board face each shell rests on along the long edges (the pour, no parts)
end_gap = 1.0;                // the end walls stop this far from the board over the bridges (their parts are 0.6 mm tall)
tie_w = 3.0;  tie_d = 0.8;    // the zip-tie grooves
// ---- round eight ------------------------------------------------------------------------------------------------------------
top_h = 11.8;                 // inside height above the board: the SMA plugs' nuts reach 11.12 (axis 6.5 + 4.62)
bot_h = 8.0;                  // below
foam_top = 3.0;  foam_bot = 6.0;
foot_h = 1.5;                 // the ledge's foot, then 45 degrees out to the 1.6 mm wall
slot_clr = 0.3;  slot_end = 1.0;   // the tongues: from the slots' sides, and from their ends (the router's corner radius)
FRAME = [0, 1, 0];

PC = COLD_SLOT_Y + slot_clr;                         // the cold-end wall, y 24.3-25.9 (the cold slot: 24-27)
PJ = SMA_SLOT_Y + SLOT_W - slot_clr - wall;          // the jack-end wall, y 142.4-144.0 (the SMA slot: 141.3-144.3)
YA = PC;  YB = PJ + wall;                            // the cover's ends
X0 = -wall - gap;  X1 = W + gap + wall;
ZT = top_h + wall;  ZB = -T - bot_h - wall;
TIES = [44.0, 100.0];                                // clear of the ports and the GNSS notches, both shells
$fn = 40;

// the GNSS jacks' notches: the plug's 8 mm hex nut (9.24 across corners) on the axis: 10.4 wide (round seven's 10),
// from the skirt to the roof's underside (the roof stays whole), stopping 0.05 short of the end wall
sma_hw = 5.2;
module edge_cut(e, a, z0, z1) {
    y0 = max(a - sma_hw, YA + wall + 0.05);  y1 = min(a + sma_hw, YB - wall - 0.05);
    if (e == 0) translate([X0 - 1, y0, z0]) cube([1 - X0 + ledge + 0.5, y1 - y0, z1 - z0]);
    if (e == 1) translate([W - ledge - 0.5, y0, z0]) cube([ledge + 0.5 + X1 - W + 1, y1 - y0, z1 - z0]);
}
// the ports: MMCX 7 mm (a straight plug's 4.2 mm sleeve, and fingers); the Tag-Connect 11.6 x 8 (its plug's 10 x 5.2)
module port(kind) {
    if (kind == "MMCX") cylinder(d = 7.0, h = 100, center = true);
    if (kind == "TC2030") cube([11.6, 8, 100], center = true);
}
module tongues(z0, z1) {
    for (s = SLOTS) let (p = s[1] == COLD_SLOT_Y ? PC : PJ)
        translate([s[0] + slot_end, p, z0]) cube([s[2] - s[0] - 2 * slot_end, wall, z1 - z0]);
}
module ties(z0, z1) { for (y = TIES) translate([X0 - 1, y - tie_w / 2, z0]) cube([X1 - X0 + 2, tie_w, z1 - z0]); }
// the space between the end walls: the foot on the board's face, then out to the wall
module cavity(z0, dir, h) {
    hull() {
        translate([ledge, YA + wall, dir > 0 ? z0 - 0.01 : z0 - foot_h]) cube([W - 2 * ledge, YB - YA - 2 * wall, foot_h + 0.01]);
        translate([-gap, YA + wall, dir > 0 ? z0 + foot_h + ledge + gap : z0 - h])
            cube([W + 2 * gap, YB - YA - 2 * wall, h - foot_h - ledge - gap + (dir > 0 ? 0 : 0.01)]);
    }
}
module under_ends(z0, z1) {                          // the end walls stand end_gap off the board, over its width
    for (y = [YA, YB - wall]) translate([-gap, y - 0.01, z0]) cube([W + 2 * gap, wall + 0.02, z1 - z0]);
}

module top_shell() {
    difference() {
        union() {
            difference() {
                translate([X0, YA, -T / 2]) cube([X1 - X0, YB - YA, T / 2 + ZT]);
                translate([-gap, YA - 1, -T]) cube([W + 2 * gap, YB - YA + 2, T]);                 // the board's place
                cavity(0, 1, top_h);
                under_ends(-0.01, end_gap);
            }
            tongues(-T / 2, end_gap + 0.01);
        }
        for (c = EDGE_CONN) edge_cut(c[2], c[3], -T / 2 - 0.01, top_h);
        intersection() {
            translate([-gap, YA + wall, top_h - 0.01]) cube([W + 2 * gap, YB - YA - 2 * wall, wall + 1.01]);
            for (c = PORTS) if (c[5] == "F") translate([c[2], c[3], 0]) rotate([0, 0, -c[4]]) port(c[1]);
        }
        ties(ZT - tie_d, ZT + 1);
    }
}

module bottom_shell() {
    difference() {
        union() {
            difference() {
                translate([X0, YA, ZB]) cube([X1 - X0, YB - YA, -T / 2 - ZB]);
                translate([-gap, YA - 1, -T]) cube([W + 2 * gap, YB - YA + 2, T]);
                cavity(-T, -1, bot_h);
                under_ends(-T - end_gap, -T + 0.01);
            }
            tongues(-T - end_gap - 0.01, -T / 2);
        }
        intersection() {
            translate([-gap, YA + wall, ZB - 1]) cube([W + 2 * gap, YB - YA - 2 * wall, wall + 1.01]);
            for (c = PORTS) if (c[5] == "B") translate([c[2], c[3], 0]) rotate([0, 0, -c[4]]) port(c[1]);
        }
        ties(ZB - 1, ZB + tie_d);
    }
}

// the port caps: a stem through the wall and the foam, a flange outside; printed flange down
module cap(kind, foam) {
    if (kind == "MMCX") { cylinder(d = 10.0, h = 1.2); cylinder(d = 6.8, h = 1.2 + wall + foam - 0.5); }
    if (kind == "TC2030") { translate([-7.3, -5.5, 0]) cube([14.6, 11, 1.2]); translate([-5.7, -3.9, 0]) cube([11.4, 7.8, 1.2 + wall + foam - 0.5]); }
}
module caps() {
    for (i = [0 : len(PORTS) - 1]) translate([(i % 5) * 17, floor(i / 5) * 14, 0])
        cap(PORTS[i][1], PORTS[i][5] == "F" ? foam_top : foam_bot);
}

module board() {
    difference() {
        translate([0, 0, -T]) linear_extrude(T) polygon(OUTLINE);
        for (s = SLOTS) translate([s[0], s[1], -T - 1]) cube([s[2] - s[0], s[3] - s[1], T + 2]);
    }
}
module foam() {
    translate([ledge, YA + wall, top_h - foam_top]) cube([W - 2 * ledge, YB - YA - 2 * wall, foam_top]);
    translate([ledge, YA + wall, -T - bot_h]) cube([W - 2 * ledge, YB - YA - 2 * wall, foam_bot]);
}

if (part == "caps") caps();
mirror(FRAME) {
    if (part == "top") top_shell();
    if (part == "bottom") bottom_shell();
    if (part == "both") {
        color("orange", 0.55) top_shell();
        color("steelblue", 0.55) bottom_shell();
        if (show_parts) {
            color("green") board();
            color("white", 0.35) foam();
            color("dimgray") for (b = PARTS_SHOW) translate([b[0], b[1], b[2]]) cube([b[3] - b[0], b[4] - b[1], b[5] - b[2]]);
        }
    }
}
