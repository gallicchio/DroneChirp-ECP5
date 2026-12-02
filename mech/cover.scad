// DroneChirp-ECP5 cover: two printed shells that close over the whole 80 x 236 mm board, top and bottom, held by M3
// screws through the board's six holes, with the regulated zone (y 27 to the SMA slot) a closed, foam-lined compartment
// in each shell.  The rest of each shell is a vented guard.  Every connector has an opening sized for its mating plug;
// the zone's MMCX test points and the pMCU's Tag-Connect (J403) have ports closed by printed caps, so they can be
// probed or programmed without taking the cover off.
//
// The pod's wall and fit rules (DroneChirp-TXR mech/cover.scad, round seven) are kept: 1.6 mm walls 0.25 mm clear of
// the board's edge, each shell resting on a 1.2 mm ledge of the board's face all round, skirts to the board's
// mid-plane, the zone's end walls over the cold slot and the SMA slot 1.0 mm above the board (the bridges' parts are
// 0.6 mm tall), closed-cell foam in the zone's roof and floor, zip-tie grooves across the zone, PETG or ASA.
// The end walls also drop tongues through the slots, so the zone is closed except over the bridges (gasketed).
// What differs from the pod's: the shells cover the whole board, screwed through its holes; the top is 11.8 mm high
// inside (the SMA plugs' nuts reach 11.1 mm), the bottom 8.0 mm with 6 mm of foam (see mech/README.md "Thermal").
//
// sim/thermal.py's "cover" cases assume the zone's part of it (h 4 W/m^2 K on both faces).  mech/README.md lists
// where this cover differs from what the model assumes.
//
//   python3 mech/build.py          (board.scad from the placement, the STLs, the check, the renders, the mass)
//
// Positions come from mech/board.scad (made from the placement by mech/board_scad.py); the sizes are set here.  The
// board's frame has y running down the board, which with z up is left-handed: every part is drawn in it and then
// mirrored in y (FRAME below), so the STLs are the real, right-handed shapes.  mech/check_cover.py un-mirrors them.

include <board.scad>

part = "both";                // "top", "bottom", "caps", "both" (the assembly, to look at), "section", "labelled"
show_parts = true;            // in "both": the parts' boxes, the board and the foam
// the guards outside the zone: "open" (a rim only: the board keeps the bare-board h sim/thermal.py assumes there) or
// "vented" (71 % open slots).  mech/thermal_cover.py: the vented guards' lower h outside the zone (5 / 15 against the
// model's 9 / 35) takes the accepted heater layout from 1.43 / 1.91 C to 4.23 / 4.82 C.
guards = "open";
// the holes: "brass" (an M3 x 10 brass hex standoff, 5 mm AF, from the board's pad to the drone's frame: about 0.1 W/K,
// the model assumes 0.04) or "petg" (the board clamped between PETG bosses: about 0.005 W/K, which alone takes the
// layout to 4.23 C)
standoffs = "brass";

// ---- the pod's rules ------------------------------------------------------------------------------------------------
wall = 1.6;                   // printed wall
gap = 0.25;                   // clearance round the board's edge
ledge = 1.2;                  // the strip of board face each shell rests on, all round (the pour, no parts)
end_gap = 1.0;                // the zone's end walls stop this far from the board (the bridges' parts are 0.6 mm tall)
tie_w = 3.0;  tie_d = 0.8;    // the zip-tie grooves across the zone
// ---- this board -------------------------------------------------------------------------------------------------------
top_h = 11.8;                 // inside height above the board: the SMA plugs' nuts reach 11.12 (axis 6.5 + 4.62)
bot_h = 8.4;                  // inside height below the board: with the floor, 10.0 mm, an M3 x 10 standoff's length
foam_top = 3.0;               // closed-cell PE foam in the zone's roof (the pod's 3 mm)
foam_bot = 6.0;               // and in its floor (two 3 mm sheets): see mech/README.md "Thermal"
boss_d = 6.4;                 // the bosses bear on the holes' 6.4 mm pads (gen/outline.HOLE_KEEP r 3.4)
screw_d = 3.4;                // M3 clearance
FRAME = [0, 1, 0];            // mirror in y: the board's frame -> right-handed

X0 = -wall - gap;  X1 = W + gap + wall;              // the outer faces
Y0 = Y_TOP - gap - wall;  Y1 = L + gap + wall;
ZT = top_h + wall;                                   // the top shell's roof, outside
ZB = -T - bot_h - wall;                              // the bottom shell's floor, outside
// the zone's end walls stand over the slots, 0.3 mm inside each slot's outer edge, so a tongue under each can drop
// through the slot's milled pieces to the board's mid-plane and meet the other shell's: the slot stays an air gap
// inside the zone, and the end wall is closed except over the bridges, where it stands end_gap above the board's
// parts and a sponge gasket closes it (mech/README.md).  The pod's end walls stood 1 mm off the board all the way
// across: a slit into the zone from outside, at each end of each shell.
slot_clr = 0.3;               // from the slot's sides
slot_end = 1.0;               // from its ends: the router rounds the drawn rectangle's corners (r up to 1.0, a 2 mm bit)
PC = COLD_SLOT_Y + slot_clr;                         // the cold-end wall, y 24.3-25.9 (the cold slot: 24-27)
PJ = SMA_SLOT_Y + SLOT_W - slot_clr - wall;          // the jack-end wall, y 142.4-144.0 (the SMA slot: 141.3-144.3)
TIES = [40.0, 113.0];                                // the zip-tie grooves (clear of the ports and the GNSS notches)
$fn = 40;

// ---- the mid-span supports (the mode helper, 2026-12-01: review finding B7; mech/modes.py, mech/README.md) ------------------
// Between the screws at y 6.5 and y 150.5 the board spans 144 mm.  The shells' walls are far stiffer than the board, but
// the board only follows them where a ledge grips its edge, which the printed fit does not guarantee.  Two posts from
// the bottom shell's floor, each with a silicone disc on its tip, press the board up against the top shell's ledge at
// mid-span, so it follows the walls whatever the fit.  mech/check_cover.py checks them; mech/modes.py reads PROPS.
props = true;                 // false: the bottom shell without them
// where each prop's disc meets the board's BOTTOM face, [x, y]: bare there (check_cover.txt lists what is nearest)
PROPS = [[7.5, 77.25], [76.0, 75.75]];
prop_d = 2.6;                 // the post's neck: all the heat it leaks passes through this
pad_d = 4.0;  pad_t = 2.0;    // the silicone disc on its tip, as bought (50 Shore A)
pad_squeeze = 0.3;            // how far the board presses the disc in, nominal
seat_d = 4.4;  seat_h = 0.9;  // the post flares at 45 degrees to a seat for the disc
rib_w = 1.6;  rib_h = 1.5;  rib_wall_h = 4.0;   // a rib along the floor from the side wall to the post, taller at the wall;
                              // it sits in a slit in the floor foam, the post in a 6.4 mm hole

// ---- openings, by kind ------------------------------------------------------------------------------------------------
// edge connectors: half width along the edge, and the top of the opening (top shell; the bottom shell's: EDGE_BOT)
//   SMA: the plug's 8 mm hex nut (9.24 across corners) on the axis at z 6.5: 10.4 wide (the pod's 10), up to the roof
//   GH: the GHR plug (9.25 wide) and a finger on its latch: 12 wide, up to the roof
//   XT30: the XT30U-F (9.9 x 5.2): 11.5 wide, to z 6.0
//   USBC: a plug's overmold at the spec's maximum (12.35 x 6.5, centred 1.655 above the board): 13.4 wide, to 5.4
//   RJ45: the jack's face (16.04 x 13.5) and 0.5 mm, the roof cut over the jack (it stands 0.1 mm above the roof)
function edge_top(kind) =
    kind == "SMA"  ? [5.2, top_h] :
    kind == "GH"   ? [6.0, top_h] :
    kind == "XT30" ? [5.75, 6.0] :
    kind == "USBC" ? [6.7, 5.4] : [0, 0];
EDGE_BOT = [["USBC", 6.7, 1.655 - 3.25 - 0.5]];      // the overmold reaches 1.6 mm below the board's top face; the
                                                      // cut runs 0.5 mm in under the board, clear of its corner

module edge_cut(e, a, hw, z0, z1, depth) {           // through the wall (and the ledge, to `depth` inside the edge)
    if (e == 0) translate([X0 - 1, a - hw, z0]) cube([1 - X0 + depth, 2 * hw, z1 - z0]);
    if (e == 1) translate([W - depth, a - hw, z0]) cube([depth + X1 - W + 1, 2 * hw, z1 - z0]);
    if (e == 2) translate([a - hw, Y0 - 1, z0]) cube([2 * hw, 1 + Y_TOP - Y0 + depth, z1 - z0]);
    if (e == 3) translate([a - hw, L - depth, z0]) cube([2 * hw, depth + Y1 - L + 1, z1 - z0]);
}

// roof connectors: MMCX a 7 mm hole (a straight plug's 4.2 mm sleeve, and fingers); TC2030 11.6 x 8 (the plug's
// 10 x 5.2 face); the button 5 mm (a pen); the microSD the lid's swing (past 90 degrees) and a finger round it
module roof_hole(kind, rot, grow = 0) {
    rotate([0, 0, -rot]) {
        if (kind == "MMCX") cylinder(d = 7.0 + 2 * grow, h = 100, center = true);
        if (kind == "TC2030") cube([11.6 + 2 * grow, 8 + 2 * grow, 100], center = true);
        if (kind == "BTN") cylinder(d = 5.0, h = 100, center = true);
        if (kind == "SD") translate([-6.9 - 2.5, -7.05 - 2.45 - 2.0, -50]) cube([13.8 + 5.0, 14.1 + 2.45 + 4.5, 100]);
    }
}

// the vented guards: slots 5 mm wide on a 7 mm pitch across the board (71 % open), in two halves either side of a
// rib down the middle, clear of the walls, the bosses and the zone's end walls
VENT_Y = [[-74.5, 21.0], [147.0, 152.0]];
vent_w = 5.0;  vent_p = 7.0;  vent_x = [[5.0, W / 2 - 1.5], [W / 2 + 1.5, W - 5.0]];
module vents() {
    difference() {
        union() {
            for (x = vent_x) {
                for (y = [VENT_Y[0][0] : vent_p : VENT_Y[0][1] - vent_w]) translate([x[0], y, -50]) cube([x[1] - x[0], vent_w, 100]);
                translate([x[0], VENT_Y[1][0], -50]) cube([x[1] - x[0], VENT_Y[1][1] - VENT_Y[1][0], 100]);
            }
        }
        for (h = HOLES) translate([h[0], h[1], -60]) cylinder(d = boss_d + 4, h = 120);
    }
}

// each boss, and a web from it to any wall within 8 mm (the corner and mid-length holes are all near one)
module bosses(z0, z1, d = boss_d) {
    for (h = HOLES) {
        translate([h[0], h[1], z0]) cylinder(d = d, h = z1 - z0);
        for (w = [[h[0] < 8, [-gap - 0.5, h[1] - d / 2]], [h[0] > W - 8, [W + gap, h[1] - d / 2]],
                  [h[1] < Y_TOP + 8, [h[0] - d / 2, Y_TOP - gap - 0.5]], [h[1] > L - 8, [h[0] - d / 2, L + gap]]])
            if (w[0]) hull() {
                translate([h[0], h[1], z0]) cylinder(d = d, h = z1 - z0);
                translate([w[1][0], w[1][1], z0]) cube([w[1][0] == h[0] - d / 2 ? d : 0.5,
                                                        w[1][0] == h[0] - d / 2 ? 0.5 : d, z1 - z0]);
            }
    }
}
module screw_holes() { for (h = HOLES) translate([h[0], h[1], -50]) cylinder(d = screw_d, h = 100); }
// the brass standoff: M3 x 10, 5.0 mm across its flats, through a hex socket in the bottom shell's boss and floor; it
// bears on the board's pad and ends flush with the floor's outside, on the drone's frame (or a washer on the bench)
standoff_af = 5.0;  standoff_sleeve = 9.0;  standoff_gap = 1.5;   // the sleeve stops 1.5 mm short of the board
module standoff_sockets() {
    for (h = HOLES) translate([h[0], h[1], -50]) rotate([0, 0, 30]) cylinder(d = (standoff_af + 0.3) / cos(30), h = 100, $fn = 6);
}
// the open guards: the roof (floor) cut away over the guard regions but for a 3 mm rim and the bosses
module guard_open() {
    difference() {
        union() {
            translate([3, Y_TOP + 3, -50]) cube([W - 6, PC - 3 - Y_TOP - 3, 100]);
            translate([3, PJ + wall + 1.5, -50]) cube([W - 6, L - 3 - PJ - wall - 1.5, 100]);
        }
        for (h = HOLES) translate([h[0], h[1], -60]) cylinder(d = standoff_sleeve + 3, h = 120);
    }
}
module partitions(z0, z1) {
    for (p = [PC, PJ]) translate([-gap - 0.01, p, z0]) cube([W + 2 * gap + 0.02, wall, z1 - z0]);
}
module tongues(z0, z1) {                             // through the slots' milled pieces, under the end walls
    for (s = SLOTS) let (p = s[1] == COLD_SLOT_Y ? PC : PJ)
        translate([s[0] + slot_end, p, z0]) cube([s[2] - s[0] - 2 * slot_end, wall, z1 - z0]);
}
module ties(z0, z1) { for (y = TIES) translate([X0 - 1, y - tie_w / 2, z0]) cube([X1 - X0 + 2, tie_w, z1 - z0]); }
module cavity_xy(z0, z1) { translate([ledge, Y_TOP + ledge, z0]) cube([W - 2 * ledge, L - Y_TOP - 2 * ledge, z1 - z0]); }
// the space inside a shell, from the board's face (z = 0, going +1 up or -1 down) to h: the ledge's foot (1.2 mm on the
// board, foot_h tall), then 45 degrees out to the wall, 1.6 mm thick from there (the pod's wall was 3.05 mm thick to the
// roof: its ledge ran the wall's whole height)
foot_h = 1.5;
module cavity(z0, dir, h) {
    hull() {
        translate([ledge, Y_TOP + ledge, dir > 0 ? z0 - 0.01 : z0 - foot_h])
            cube([W - 2 * ledge, L - Y_TOP - 2 * ledge, foot_h + 0.01]);
        translate([-gap, Y_TOP - gap, dir > 0 ? z0 + foot_h + ledge + gap : z0 - h])
            cube([W + 2 * gap, L - Y_TOP + 2 * gap, h - foot_h - ledge - gap + (dir > 0 ? 0 : 0.01)]);
    }
}

// the connector labels (the label helper, 2026-11-26): each RF connector's two lines (gen/silk.py's LABELS, the same as on
// the silkscreen), debossed LABEL_DEPTH into the shell's outside beside its notch or port, read from outside (a floor
// label from below, a wall label from that side).  Debossed, not raised: the shells print roof (floor) down.
// mech/labels.py places them (board.scad's LABELS) clear of the caps' flanges, the zip-tie grooves and the faces' edges
module label_lines(l) {
    translate([0, LABEL_PITCH / 2 - LABEL_SIZE / 2]) text(l[1], size = LABEL_SIZE, font = LABEL_FONT, halign = "center");
    translate([0, -LABEL_PITCH / 2 - LABEL_SIZE / 2]) text(l[2], size = LABEL_SIZE, font = LABEL_FONT, halign = "center");
}
module label_cut(l) {                                // mirror([0, 1, 0]): undo FRAME's, so the letters read right
    if (l[6] == "F") translate([l[3], l[4], ZT - LABEL_DEPTH]) mirror([0, 1, 0])
        linear_extrude(LABEL_DEPTH + 1) rotate(l[5]) label_lines(l);
    if (l[6] == "B") translate([l[3], l[4], ZB - 1]) mirror([0, 1, 0]) mirror([1, 0, 0])
        linear_extrude(LABEL_DEPTH + 1) rotate(l[5]) label_lines(l);
    if (l[6] == "R") translate([l[3] - LABEL_DEPTH, l[4], l[7]]) mirror([0, 1, 0]) rotate([90, 0, 90])
        linear_extrude(LABEL_DEPTH + 1) label_lines(l);
    if (l[6] == "L") translate([l[3] + LABEL_DEPTH, l[4], l[7]]) mirror([0, 1, 0]) rotate([90, 0, -90])
        linear_extrude(LABEL_DEPTH + 1) label_lines(l);
}

// a prop: the rib on the floor from the side wall, the post, its seat.  Its tip stops pad_t - pad_squeeze short of the
// board's bottom face
module prop(p) {
    zf = -T - bot_h;  zt = -T - (pad_t - pad_squeeze);
    xw = p[0] < W / 2 ? -gap - 0.5 : W + gap;                       // 0.5 mm into the side wall
    hull() {
        translate([p[0] - rib_w / 2, p[1] - rib_w / 2, zf - 0.01]) cube([rib_w, rib_w, rib_h + 0.01]);
        translate([xw, p[1] - rib_w / 2, zf - 0.01]) cube([0.5, rib_w, rib_wall_h + 0.01]);
    }
    translate([p[0], p[1], zf]) cylinder(d = prop_d, h = zt - seat_h - zf);
    translate([p[0], p[1], zt - seat_h]) cylinder(d1 = prop_d, d2 = seat_d, h = seat_h);
}

// ---- the top shell: z = 0 is the board's top face ------------------------------------------------------------------------
module top_shell() {
    difference() {
        union() {
            difference() {
                translate([X0, Y0, -T / 2]) cube([X1 - X0, Y1 - Y0, T / 2 + ZT]);
                translate([-gap, Y_TOP - gap, -T]) cube([W + 2 * gap, L - Y_TOP + 2 * gap, T]);   // the board's place
                cavity(0, 1, top_h);
            }
            partitions(end_gap, top_h + 0.01);
            tongues(-T / 2, end_gap + 0.01);
            bosses(0, top_h + 0.01);
        }
        screw_holes();
        for (c = EDGE_CONN) let (s = edge_top(c[1])) if (s[0] > 0)
            edge_cut(c[2], c[3], s[0], -T / 2 - 0.01, s[1], ledge + 0.5);
        translate([RJ45_BODY[0] - 0.5, Y0 - 1, -T / 2 - 0.01])                                 // the RJ45
            cube([RJ45_BODY[3] - RJ45_BODY[0] + 1.0, RJ45_BODY[4] + 0.5 - Y0 + 1, ZT + T]);
        intersection() {                                                                      // roof openings, to the walls
            translate([-gap, Y_TOP - gap, top_h - 0.01]) cube([W + 2 * gap, L - Y_TOP + 2 * gap, wall + 1.01]);
            union() {
                for (c = ROOF_CONN) translate([c[2], c[3], 0]) roof_hole(c[1], c[4]);
                for (d = LEDS) translate([d[0], d[1], 0]) cylinder(d = 2.0, h = 100, center = true);
                if (guards == "vented") vents();
                if (guards == "open") guard_open();
            }
        }
        ties(ZT - tie_d, ZT + 1);
        for (l = LABELS) if (l[6] != "B") label_cut(l);
    }
}

// ---- the bottom shell: z = -T is the board's bottom face -----------------------------------------------------------------
module bottom_shell() {
    difference() {
        union() {
            difference() {
                translate([X0, Y0, ZB]) cube([X1 - X0, Y1 - Y0, -T / 2 - ZB]);
                translate([-gap, Y_TOP - gap, -T]) cube([W + 2 * gap, L - Y_TOP + 2 * gap, T]);
                cavity(-T, -1, bot_h);
            }
            partitions(-T - bot_h - 0.01, -T - end_gap);
            tongues(-T - end_gap - 0.01, -T / 2);
            if (standoffs == "brass") bosses(-T - bot_h - 0.01, -T - standoff_gap, standoff_sleeve);
            else bosses(-T - bot_h - 0.01, -T);
            if (props) for (p = PROPS) prop(p);
        }
        if (standoffs == "brass") standoff_sockets(); else screw_holes();
        for (c = EDGE_CONN) for (b = EDGE_BOT) if (c[1] == b[0])
            edge_cut(c[2], c[3], b[1], b[2], -T / 2 + 0.01, 0.5);
        intersection() { cavity_xy(ZB - 1, -T - bot_h + 0.01); if (guards == "vented") vents(); else guard_open(); }
        ties(ZB - 1, ZB + tie_d);
        for (l = LABELS) if (l[6] == "B") label_cut(l);
    }
}

// ---- the port caps: a stem through the roof and its foam, a flange on top; printed flange down -----------------------------
module cap(kind) {
    if (kind == "MMCX") { cylinder(d = 10.0, h = 1.2); cylinder(d = 6.8, h = 1.2 + wall + foam_top - 0.5); }
    if (kind == "TC2030") { translate([-7.3, -5.5, 0]) cube([14.6, 11, 1.2]); translate([-5.7, -3.9, 0]) cube([11.4, 7.8, 1.2 + wall + foam_top - 0.5]); }
}
module caps() {
    zc = [for (c = ROOF_CONN) if (c[5]) c];
    for (i = [0 : len(zc) - 1]) translate([(i % 5) * 17, floor(i / 5) * 14, 0]) cap(zc[i][1]);
}

// ---- the assembly, to look at -------------------------------------------------------------------------------------------
module board() {
    difference() {
        translate([0, Y_TOP, -T]) cube([W, L - Y_TOP, T]);
        for (s = SLOTS) translate([s[0], s[1], -T - 1]) cube([s[2] - s[0], s[3] - s[1], T + 2]);
        for (h = HOLES) translate([h[0], h[1], -T - 1]) cylinder(d = 3.2, h = T + 2);
    }
}
module foam() {
    translate([ledge, PC + wall, top_h - foam_top]) cube([W - 2 * ledge, PJ - PC - wall, foam_top]);
    translate([ledge, PC + wall, -T - bot_h]) cube([W - 2 * ledge, PJ - PC - wall, foam_bot]);
}

if (part == "caps") caps();                          // round or symmetric: printed as drawn
mirror(FRAME) {
    if (part == "top") top_shell();
    if (part == "bottom") bottom_shell();
    if (part == "both" || part == "section") {
        intersection() {
            union() {
                color("orange", 0.55) top_shell();
                color("steelblue", 0.55) bottom_shell();
                if (show_parts) {
                    color("green") board();
                    color("white", 0.35) foam();
                    color("dimgray") for (b = PARTS_SHOW) translate([b[0], b[1], b[2]]) cube([b[3] - b[0], b[4] - b[1], b[5] - b[2]]);
                }
            }
            if (part == "section") translate([-20, -100, -40]) cube([W / 2 + 20, 300, 80]);
        }
    }
}

// the labels' close-ups (mech/build.py): the built STLs as printed (the deboss as cut, which the preview of the CSG
// draws poorly), opaque, with the board and its parts
if (part == "labelled") {
    color("orange") import("cover_top.stl");
    color("steelblue") import("cover_bottom.stl");
    mirror(FRAME) {
        color("green") board();
        color("dimgray") for (b = PARTS_SHOW) translate([b[0], b[1], b[2]]) cube([b[3] - b[0], b[4] - b[1], b[5] - b[2]]);
    }
}
