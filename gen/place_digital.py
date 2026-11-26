"""DroneChirp-ECP5's digital region by hand: the chips and connectors (ANCHORS), and in hand_place() every part whose
place matters more than the rules can know (the FPGA's and the eMMC's decoupling on their vias, each switching
regulator's loop, the LDOs, the shunts, the test pads, the LEDs).  gen/placement.py hangs every other part on its pins by
its rules.  Board millimetres, the pod's frame (gen/outline.py): x 0-80 across, y down; the digital region is y -80
(the top edge) to 13 (where the pod's cold end starts).  (x, y, rotation CCW, side).

The floorplan (2026-11-25, the digital-region helper; docs/images/ecp5/placement_digital.png):

  top edge     the XT30 (the drone's 7-26 V, mouth up, clear of the corner hole and the fiducial), the status LEDs,
               the USB-C (its PCB-edge line on the board edge), the RJ45 (mouth up)
  left column  under the XT30 the input protection (fuse, TVS, the LM74800's back-to-back FETs, the 47 uF, the
               INA226's shunt), then the main LM76005 laid as its data sheet's 10.1 asks (the input capacitors on PVIN
               and PGND, the IHLP inductor 1.9 mm off the SW pins, the output capacitors at its far pad, the feedback
               divider under FB, away from SW), the main mux and its monitor; under them the hinged-lid microSD (3 mm
               above its hinge kept free of tall parts) and the Cube's TELEM on the left edge
  middle       the FT2232H under the USB-C (USB pins up, the USBLC6 underneath between them), the SDRAM north of the
               FPGA with its long axis pointing at it (ECP5-2ADC-2DAC's river; rotscan() below chose rot 0), the FPGA
               (rows W/Y, the SerDes, face the pod), the eMMC at bank 7's corner, the flash, JTAG and PROG at bank 8
  right        under the RJ45 the 3.3 V LM61460; the PHY close to bank 2 (the RGMII short, the MDI pairs run up to the
               jack); east of the FPGA the core TLV62569 at the east face's quiet rows K-N, the VCCA and 2.5 V LDOs and
               the SerDes' four beads at the package's south-east corner, the INA3221s; the heaters' own LM76005 low on
               the right, 49 mm from the main one and nearest the pod's heaters
  kept free    the band south of the FPGA on the top (its SerDes pairs leave on F.Cu into the pod: SERDES_CORRIDOR),
               the river between the SDRAM and the FPGA, bank 6's west face (its lines leave on In2/In3 to the pod);
               since the first routes (2026-11-25 evening, the digital-region helper): the FPGA's W, N and E escape-end
               zones on both sides (end_zones), and FAN_KEEP beside the SDRAM's and the PHY's pin rows for the rules'
               parts (their fan-outs)
  bottom       the FPGA's decoupling on its vias and in rows round the package (the S rows and the corners), the eMMC's on
               its vias, the SDRAM's under its body with the 25 MHz oscillator, the IMU and the FPGA's TMP1075, the
               USBLC6, the test pads in a row along y 10.4
  south-west   underneath, by the flash, JTAG and PROG: the FPGA-end parts of banks 6 and 8 in single rows (the P2C and
               REF_MON terminations, the configuration, flash and JTAG pull-ups, the F9P links' pull-ups); the F9P
               links' TCA4307s and TIMEPULSE buffer on top below the JTAG pad
  resistor rows  single upright rows (rows()): each pad a 0.3 mm via's room straight off its end, nothing over them
"""
import math, os, sys
import outline as O

TOP = O.DIG_Y0                    # -80


def at(x, y, rot=0, side="F"):
    return (float(x), float(y), float(rot), side)


FPGA_XY = (41.0, -14.5)
SDRAM_XY = (44.0, -41.0)
EMMC_XY = (23.25, -26.75)
ANCHORS = {
    # ---- the top edge ----
    # XT30PW-M (KiCad's AMASS footprint: the pins at y 0, the body and its mouth toward -y, 13.6 mm): mouth up, its
    # face 1 mm in from the edge, clear of the M3 hole at (4, -76) and the fiducial at (10, -77.5)
    "J1301": at(21.5, TOP + 1.0 + 13.6, 0),
    # USB4105: its "PCB Edge" line (Dwgs.User, local y +3.675) on the board edge, mouth up (rot 180)
    "J1201": at(44.0, TOP + 3.675, 180),
    # HR911130A (gen/footprints_board: the jack's mouth is its LED end, -y): mouth up, 1 mm in, clear of the M3 hole
    "J1101": at(63.8, TOP + 1.0 + 11.2, 0),
    # ---- the drone's power: protection (left column, under the XT30) ----
    "F1301": at(16.5, -60.5, 90),              # under the XT30's + pin
    "D1301": at(21.7, -60.6, 0),               # TVS beside the fuse's output, its ground pad by the XT30's - pin
    "Q1301": at(17.5, -55.0, 0),               # the LM74800's back-to-back FETs, drains facing
    "Q1302": at(25.4, -55.0, 180),
    "U1301": at(21.5, -50.0, 0),               # LM74800 between and under them
    "C1305": at(33.45, -58.5, 90),             # the 47 uF after the FETs (+ pad down, by Q1302's sources)
    "U1302": at(30.3, -47.3, 0),               # INA226 on the drone input, at its shunt R1306
    # ---- the main 5 V LM76005 (its loop's parts are laid by hand_place) ----
    "U1303": at(22.8, -42.2, 0),
    # the main mux, at the buck's output (1.6 mm west since 2026-11-25: the SDRAM's west pins fan out to x 33.7)
    "U1304": at(32.9, -38.2, 0),
    "U1310": at(66.6, 7.4, 0),                 # INA3221: +2V5, +3V3_DLY (the pod's delay chip), +5V_BUCK
    # ---- USB: the receptacle, the FT2232H under it (USB pins up), its crystal and EEPROM on its right ----
    "U1202": at(44.0, -61.2, 270),
    "U1201": at(44.0, -69.55, 0, "B"),         # USBLC6 underneath, between the receptacle and the FT2232H
    "Y1201": at(52.8, -66.0, 90),
    "U1203": at(53.1, -60.5, 0),
    # ---- the FPGA, its memory and clock ----
    "U1001": at(FPGA_XY[0], FPGA_XY[1], 0),
    "U1002": at(SDRAM_XY[0], SDRAM_XY[1], 0),  # long axis toward the FPGA (rotscan(): rot 0, commands nearest it)
    # 25 MHz underneath the SDRAM's body (free on the bottom: no exposed pad, every pin fans outward), 8 mm north of
    # CLK25's escape end; it stood in the north face's end zone (end_zones) under the river
    "X1001": at(44.0, -34.0, 0, "B"),
    "U1003": at(22.0, -5.0, 0),                # flash, by bank 8's corner (south-west)
    "J1202": at(12.5, 0.0, 0),                 # Tag-Connect JTAG, bank 8's side
    "SW1001": at(21.0, 1.6, 0),                # PROG
    "U1416": at(44.0, -38.5, 0, "B"),          # IMU (INT1/INT2 on bank 7) underneath the SDRAM (was in the N end zone)
    # ---- the eMMC at bank 7's corner, the microSD beside it, the Cube's TELEM on the left edge ----
    "U1505": at(EMMC_XY[0], EMMC_XY[1], 180),  # its signal balls (rows A, B, column 5) toward the FPGA
    "J1501": at(8.6, -26.4, 0),                # DM3CS-SF: the lid hinges up (y -34), the contacts face down
    "J1502": at(4.3, -6.0, 270),               # GH-6 TELEM: mouth out of the left edge
    "U1503": at(12.4, -8.4, 0), "U1504": at(12.4, -4.8, 0),       # its buffers, by the connector
    "U1501": at(14.6, -12.0, 0),               # the card's power switch, under the socket's contacts
    # the F9P links' TCA4307s and F9P B's TIMEPULSE buffer near bank 6 (their connectors are the RF helper's)
    # (U1507 and U1508, F9P B's, go by its connector J902 in hand_place)
    "U1506": at(12.8, 4.4, 0),                 # south-west, under the JTAG pad, on bank 6's way to the pod
    # ---- Ethernet: the PHY by bank 2 (MDI up to the jack), its crystal on its right ----
    # (2 mm east of where it was, 2026-11-25: its west pins and the SDRAM's east pins fan out into the same 6 mm)
    "U1101": at(62.0, -50.2, 270),
    "Y1101": at(67.9, -50.6, 90),
    # ---- the 3.3 V LM61460 north-east of the FPGA (the RGMII passes under it on In2/In3, In1 between) ----
    "U1305": at(57.95, -31.9, 90),             # (1.5 mm east since 2026-11-25: its VIN1 side faces the SDRAM's east pins)
    # ---- the FPGA's own rails east of the package: core buck, VCCA and 2.5 V LDOs, the monitor ----
    "U1306": at(57.4, -16.6, 0),               # TLV62569 at the east face's rows K-N, past its end zone
    "U1307": at(55.8, -4.4, 0),                # VCCA (feeds VCCA, and VCCHTX/VCCHRX through their beads)
    "U1308": at(63.6, -4.4, 0),                # +2V5 (VCCAUX and VCCAUXA through their beads)
    "U1309": at(70.4, -6.5, 0),                # INA3221: VCCA, VBUS, +1V2
    # the SerDes' beads (TN-02038 3.1: 120 ohm + 10 uF + 100 nF a ball) between the LDOs and the package's corner
    "FB1301": at(51.9, -0.4, 90), "FB1302": at(53.8, -0.4, 90),
    "FB1303": at(63.6, -0.2, 0), "FB1304": at(63.6, 1.6, 0),
    # ---- the heaters' own LM76005, low on the right ----
    "U1313": at(71.57, -36.7, 90),             # input capacitors up, SW pins and the inductor down, FB to the right
    "U1311": at(77.0, -16.0, 0), "U1312": at(76.6, -7.0, 90),     # the heaters' mux and INA226
    # ---- the DCU1 TX2 test port ----
    "J1003": at(53.6, 6.6, 0), "J1004": at(59.0, 6.6, 0),
    # ---- telemetry by its heat source ----
    "U1408": at(44.0, -44.3, 90, "B"),         # TMP1075: the FPGA and the SDRAM (underneath it; out of the end zones)
    "U1409": at(62.0, -54.6, 0, "B"),          # the PHY (underneath its MDI side: it stood in its west pins' fan)
    "U1410": at(12.0, -43.7, 0, "B"),          # the main buck (under its inductor)
    "U1411": at(59.0, -38.0, 0, "B"),          # the 3.3 V buck (under it)
    "U1412": at(61.8, -22.2, 90),              # the 1.2 V buck
    "U1413": at(18.0, -55.0, 0, "B"),          # the drone input (under the first FET)
    "U1415": at(6.0, O.L - 9.0, 0),            # BME688: the far end's corner, outside the zone, away from heat
}


# ------------------------------------------------------------------------------------------------- helpers
def _pl():
    import placement as PL
    return PL


def short(net):
    return (net or "").split("/")[-1]


def lp(P, chip, lx, ly):
    """A point in `chip`'s footprint frame, on the board."""
    return _pl().place_pt((lx, ly), P.pos[chip])


def put2(P, ref, pads, side="F", fixed=True):
    """A two-pad part with its pads where `pads` says ({net (last path part): board (x, y)}): centred between the
    targets, turned so each pad is nearest its own target.  Refuses (and says so in the report) if the part's nets are
    not the plan's."""
    PL = _pl()
    if ref not in P.comps:
        P.report.append("place_digital: %s is not on this board (skipped)" % ref)
        return False
    fpp = P.fp(ref)["pads"]
    nums = sorted(fpp, key=lambda n: (len(n), n))[:2]
    want = {}
    for n in nums:
        net = short(P.pin_net.get((ref, n), ""))
        if net not in pads:
            P.report.append("place_digital: %s.%s is on %s, the plan has %s (not placed)" % (ref, n, net, sorted(pads)))
            return False
        want[n] = pads[net]
    cx = sum(p[0] for p in want.values()) / 2
    cy = sum(p[1] for p in want.values()) / 2
    best = None
    for rot in (0, 90, 180, 270):
        got = {n: PL.place_pt(fpp[n][:2], (cx, cy, rot, side)) for n in nums}
        err = sum(math.hypot(got[n][0] - want[n][0], got[n][1] - want[n][1]) for n in nums)
        if best is None or err < best[0] - 1e-9:
            best = (err, rot)
    P.pos[ref] = at(cx, cy, best[1], side)
    if fixed:
        P.chain_parts.add(ref)
        P.snug.add(ref)
    return True


def put_local(P, ref, chip, pads, side="F"):
    """put2 with the targets in `chip`'s footprint frame."""
    return put2(P, ref, {net: lp(P, chip, *xy) for net, xy in pads.items()}, side)


def put_at(P, ref, x, y, rot=0, side="F"):
    if ref not in P.comps:
        P.report.append("place_digital: %s is not on this board (skipped)" % ref)
        return False
    P.pos[ref] = at(x, y, rot, side)
    P.chain_parts.add(ref)
    P.snug.add(ref)
    return True


def nets_of(P, ref):
    return {short(P.pin_net.get((ref, n), "")) for n in P.fp(ref)["pads"]}


def grid(P, refs, x0, y0, nx, dx, dy, side="F", vertical=True):
    """Small two-pad parts in rows: nx to a row from (x0, y0), dx apart, rows dy apart; upright (rot 90) or lying."""
    k = 0
    for ref in refs:
        if ref not in P.comps or ref in P.pos:
            continue
        put_at(P, ref, x0 + (k % nx) * dx, y0 + (k // nx) * dy, 90 if vertical else 0, side)
        k += 1


def rows(P, refs, x0, y0, nx, dx, dy, side="F", stagger=0.5, skip=()):
    """Two-pad parts upright in single rows, each pad with a 0.3 mm via's room straight off its end
    (gen/routes.crowded_pad_vias tries the part's axis first: 0.54 mm past the pad's centre, 0.31 mm clear of the
    neighbours at 1.0 mm): nx to a row from (x0, y0), dx apart, rows dy apart, every other row shifted stagger * dx.
    Rows must not face at less than 2.6 mm (the two inner pads' vias 0.46 mm apart, pad to pad 1.54) and nothing may
    stand over them on the other side (a via goes through).  `skip`: slot numbers left empty.  The first routes left
    every pad of the old rows (1.0-1.05 mm apart, facing at 2.1 mm, over other rows on the other side) walled in its own
    1 mm pocket (build/route_first_pass_fails.txt: the eMMC's, the configuration pull-ups, the delay chip's)."""
    k = 0
    for ref in refs:
        if ref not in P.comps or ref in P.pos:
            continue
        while k in skip:
            k += 1
        r, c = divmod(k, nx)
        put_at(P, ref, x0 + c * dx + (stagger * dx if r % 2 else 0.0), y0 + r * dy, 90, side)
        k += 1


def under_qfp(P, chip, caps, d=2.3, side="B"):
    """Each decoupling capacitor underneath its chip, on the inward side of the supply pin it serves (caps: [(ref,
    pin)]): its supply pad d mm in from the pin, its ground pad 1 mm further, pointing at the chip's centre."""
    cx, cy = P.pos[chip][:2]
    for item in caps:
        ref, pin = item[:2]
        shift = item[2] if len(item) > 2 else 0.0          # along the pin row, toward the chip's middle (corners)
        if ref not in P.comps:
            continue
        px, py = P.pad_xy(chip, pin)
        nx, ny = cx - px, cy - py
        if abs(nx) > abs(ny):
            nx, ny = (1.0 if nx > 0 else -1.0), 0.0
            px, py = px, py + math.copysign(shift, cy - py)
        else:
            nx, ny = 0.0, (1.0 if ny > 0 else -1.0)
            px, py = px + math.copysign(shift, cx - px), py
        rail = short(P.pin_net[(chip, pin)])
        put2(P, ref, {rail: (px + nx * d, py + ny * d), "GND": (px + nx * (d + 0.96), py + ny * (d + 0.96))}, side=side)


# ------------------------------------------------------------------------------------------------- the regulators
def lm76005(P, chip, L, cin, chf, cout, cbulk, boot, vcc, rt, ss, rfbt, rfbb, cff, cvo, sync, pfx, compact=False):
    """One LM76005 as its data sheet's section 10.1 lays it, in the chip's own frame (pin 1 top left; SW pins 1-5 down
    the left side's top; PVIN 20-22 and PGND 24-30 on the right and the top; FB at the bottom left):
      * the input's two 100 nF right against PVIN/PGND, then the two 4.7 uF: the hot loop is the capacitors and the
        pins, nothing else (10.1.1 item 1, 10.1.2);
      * the IHLP inductor 1.9 mm off the SW pins, its SW pad nearest them: the switch node is a 4 mm stub;
      * the boot and VCC capacitors in the gap between, at their pins; RT and SS below VCC;
      * the feedback divider and Cff under the FB pin, on the side away from SW, RFBB to ground at FB (item 3);
      * the output 1210s at the inductor's far pad (compact: side by side under it, for the heaters' one standing on
        the right edge), the 220 uF beside them."""
    vo = short(P.pin_net[(chip, "9")])
    sw, bt, vc = pfx + "_SW", pfx + "_BOOT", pfx + "_VCC"
    put_local(P, L, chip, {sw: (-6.39, -1.5), vo: (-15.41, -1.5)})
    vin = short(P.pin_net[(chip, "21")])
    if compact:
        put_local(P, cout[0], chip, {vo: (-16.3, 5.55), "GND": (-13.35, 5.55)})
        put_local(P, cout[1], chip, {vo: (-11.6, 5.55), "GND": (-8.65, 5.55)})
        put_local(P, cin[1], chip, {vin: (5.95, 2.75), "GND": (5.95, 5.7)})
    else:
        put_local(P, cout[0], chip, {vo: (-19.05, -2.53), "GND": (-19.05, -5.47)})
        put_local(P, cout[1], chip, {vo: (-19.05, -0.47), "GND": (-19.05, 2.47)})
        put_local(P, cin[1], chip, {vin: (8.35, 0.71), "GND": (8.35, -2.24)})
    put_local(P, chf[0], chip, {vin: (3.15, -0.29), "GND": (3.15, -1.25)})
    put_local(P, chf[1], chip, {vin: (4.15, -0.29), "GND": (4.15, -1.25)})
    put_local(P, cin[0], chip, {vin: (5.95, 0.71), "GND": (5.95, -2.24)})
    put_local(P, boot, chip, {sw: (-3.6, -0.98), bt: (-3.6, -0.02)})
    put_local(P, vcc, chip, {vc: (-3.6, 1.18), "GND": (-3.6, 2.73)})
    put_local(P, rt, chip, {pfx + "_RT": (-3.6, 3.98), "GND": (-3.6, 5.0)})
    put_local(P, ss, chip, {pfx + "_SS": (-3.6, 6.0), "GND": (-3.6, 6.96)})
    fb = pfx + "_FB"
    put_local(P, rfbb, chip, {fb: (-1.11, 4.25), "GND": (-2.13, 4.25)})
    put_local(P, rfbt, chip, {fb: (-0.06, 4.25), vo: (0.96, 4.25)})
    put_local(P, cff, chip, {fb: (-0.03, 5.3), vo: (0.93, 5.3)})
    put_local(P, cvo, chip, {vo: (-1.14, 5.3), "GND": (-2.1, 5.3)})
    put_local(P, sync, chip, {pfx + "_SYNC": (2.0, 4.25), vc: (3.02, 4.25)})


def lm61460(P):
    """The 3.3 V LM61460 (U1305) as its data sheet's 11.1 and figure 11-2: a 100 nF across each VIN/PGND pin pair
    (VIN1/PGND1 under the chip, VIN2/PGND2 over it), then the 10 uF and 22 uF; the boot capacitor and its 0 ohm at
    CBOOT/RBOOT; the inductor at the SW bar's end (right); VCC's 1 uF at VCC/AGND; the feedback divider at FB on the
    left, away from SW; RT at its pin; the output capacitors at the inductor's far pad, then the 10 mohm shunt."""
    c = "U1305"
    put_local(P, "C1329", c, {"+5V": (0.52, 2.75), "GND": (1.48, 2.75)})
    put_local(P, "C1330", c, {"+5V": (0.52, -2.75), "GND": (1.48, -2.75)})
    put_local(P, "C1327", c, {"+5V": (-0.1, 4.1), "GND": (1.45, 4.1)})
    put_local(P, "C1328", c, {"+5V": (-0.1, -4.1), "GND": (1.45, -4.1)})
    # the 22 uF input bulk on the bottom under the chip (no exposed pad, so no thermal vias there)
    put_local(P, "C1325", c, {"+5V": (-0.45, 1.25), "GND": (1.45, 1.25)}, side="B")
    put_local(P, "C1326", c, {"+5V": (-0.45, -1.25), "GND": (1.45, -1.25)}, side="B")
    put_local(P, "L1302", c, {"B3_SW": (4.4, 0.0), "ISNS_3V3": (7.4, 0.0)})
    put_local(P, "R1320", c, {"B3_CBOOT": (-1.48, -2.75), "B3_RBOOT": (-0.46, -2.75)})
    put_local(P, "C1332", c, {"B3_CBOOT": (-2.3, -4.0), "B3_SW": (-1.34, -4.0)})
    put_local(P, "C1331", c, {"B3_VCC": (-3.0, -0.53), "GND": (-3.0, 0.43)})
    put_local(P, "R1323", c, {"B3_FB": (-4.0, 0.55), "GND": (-4.0, -0.47)})
    put_local(P, "R1322", c, {"B3_FB": (-4.0, 1.6), "+3V3": (-4.0, 2.62)})
    put_local(P, "C1337", c, {"B3_FB": (-5.0, 1.6), "+3V3": (-5.0, 2.56)})
    put_local(P, "R1319", c, {"B3_RT": (-1.45, 2.75), "GND": (-2.47, 2.75)})
    put_local(P, "C1334", c, {"ISNS_3V3": (10.0, 0.95), "GND": (10.0, -0.95)})
    # (the second underneath the first: beside it on top it stood in the PHY's RX resistors' row, 2026-11-25)
    put_local(P, "C1335", c, {"ISNS_3V3": (10.0, 0.95), "GND": (10.0, -0.95)}, side="B")
    put_local(P, "C1336", c, {"ISNS_3V3": (11.05, -2.5), "GND": (11.05, -4.4)})
    put_local(P, "C1333", c, {"ISNS_3V3": (9.95, 2.4), "GND": (9.95, 3.36)})
    put_local(P, "R1321", c, {"ISNS_3V3": (5.6, 3.9), "+3V3": (8.55, 3.9)})


def tlv62569(P):
    """The core 1.2 V TLV62569 (U1306, SOT-23-5) as its data sheet's 10.1 and figure 20: the input's 10 uF across VIN
    (pin 4) and GND (pin 2) beside the chip, the inductor straight off SW (pin 3), the two 22 uF at its far pad, the
    feedback divider at FB (pin 5) on the side away from SW, the 10 mohm shunt into +1V2 toward the FPGA."""
    c = "U1306"
    put_local(P, "C1338", c, {"+3V3": (2.95, 0.6), "GND": (2.95, -0.95)})
    put_local(P, "L1303", c, {"C_SW": (-1.5, 4.0), "ISNS_1V2": (1.5, 4.0)})
    put_local(P, "C1339", c, {"ISNS_1V2": (4.3, 3.5), "GND": (4.3, 5.4)})
    put_local(P, "C1340", c, {"ISNS_1V2": (6.4, 3.5), "GND": (6.4, 5.4)})
    put_local(P, "R1325", c, {"C_FB": (1.14, -2.35), "+1V2": (2.16, -2.35)})
    put_local(P, "R1326", c, {"C_FB": (0.1, -2.35), "GND": (-0.92, -2.35)})


def tps7a94(P, c, nr, cnr, rfbt, rfbb, cin, cout, rsh, out, fb, nrnet):
    """A TPS7A9401 (DSC0010J): IN pins 1-3 on the left, OUT 9-10 and SNS 8 on the right; the input's 10 uF at IN, the
    output's at OUT, its shunt over the chip, NR's capacitor and resistor at NR (7), the FB/PG divider at pin 5."""
    isns = short(P.pin_net[(c, "9")])
    put_local(P, cin, c, {"+3V3": (-2.95, -0.75), "GND": (-2.95, 0.8)})
    put_local(P, cout, c, {isns: (2.95, -1.55), "GND": (2.95, 0.0)})
    put_local(P, rsh, c, {isns: (1.4, -3.3), out: (-1.4, -3.3)})
    # NR's capacitor and resistor and the FB/PG divider: the rules hang them at their pins (7, 5)


# ------------------------------------------------------------------------------------------------- the FPGA's decoupling
FPGA_RAIL_ORDER = ["+1V2_HTX", "+1V2_HRX", "+1V2_VCCA", "+2V5_AUXA", "+2V5_AUX", "+1V2", "+3V3"]
CRT = {"0402": (0.91, 0.46), "0603": (1.48, 0.73)}      # KiCad's courtyards: used only when a part has none


def half_court(P, ref):
    """The courtyard's half sizes of `ref`'s footprint (centred chip parts): the trimmed under-BGA 0402
    (gen/footprints_board.c0402_bga, 0.775 x 0.375) packs onto adjacent 0.8 mm rows, KiCad's 0402 (0.91 x 0.46) does
    not."""
    x0, y0, x1, y1 = P.fp(ref)["court"]
    return (max(-x0, x1), max(-y0, y1))


def _box(cx, cy, half, horiz, gap=0.0):
    hw, hh = CRT[half] if isinstance(half, str) else half
    if not horiz:
        hw, hh = hh, hw
    return (cx - hw - gap, cy - hh - gap, cx + hw + gap, cy + hh + gap)


def _hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def other_bottom_boxes(P):
    return [P.bbox(r) for r, pos in P.pos.items() if pos[3] == "B" or P.fp(r)["tht"]]


def fpga_decaps(P):
    """The FPGA's decoupling on the bottom (ECP5-2ADC-2DAC's build_pcb.bga_caps): each 100 nF spans a supply ball's
    via and a ground ball's via 0.8 mm away, each 10 uF a supply via and a ground via 1.6 mm apart, a supply ball
    without a capacitor first, the SerDes' supplies first (TN-02038 3: the quiet supplies' bypass nearest their balls).
    What does not fit takes the nearest free place in rows round the package, also on the bottom."""
    import bga
    PL = _pl()
    E = bga._escape(P)
    caps = {}
    for ref in sorted(P.comps, key=PL.refkey):
        s = P.sch.get(ref)
        if not s or s[0] != "fpga.kicad_sch" or s[2] < 550 or not ref.startswith("C") or ref in P.pos:
            continue
        nets = nets_of(P, ref)
        rail = [n for n in nets if n != "GND"]
        if "GND" not in nets or len(rail) != 1:
            continue
        size = "0603" if "0603" in P.comps[ref]["fp"] else "0402"
        caps.setdefault(rail[0], {}).setdefault(size, []).append(ref)
    sites = bga.cap_sites(P)
    fx, fy = P.pos["U1001"][:2]
    keep = [k[:4] for k in bga.keepouts(P)[1:]]           # the B.Cu escapes
    # every legal site, then the largest set that fits together (a greedy independent set: the site with the fewest
    # conflicts first, the SerDes' supplies before the others), as many per rail as it has capacitors of that size
    want = {(r, z): list(v) for r, d in caps.items() for z, v in d.items()}
    cand = []
    for (r_, sz, br, bg) in sites:
        if (r_, sz) not in want:
            continue
        cx, cy = fx + (br[0] + bg[0]) / 2, fy + (br[1] + bg[1]) / 2
        horiz = abs(br[1] - bg[1]) < 1e-6
        half = half_court(P, want[(r_, sz)][0])
        box = _box(cx, cy, half, horiz)
        if any(_hit(box, k) for k in keep):
            continue
        # 0.04 mm between courtyards: the trimmed 0402's pads (gen/footprints_board.c0402_bga) end 0.035 mm inside its
        # courtyard at each end and 0.065 mm at each side, so neighbours keep the ball field's 0.1 mm copper to copper
        # (KiCad's pads ended 0.015 mm inside: two in line on one column stood 0.08 mm apart, the router's first trial;
        # an 0.08 mm margin instead would have left 37 sites of 50)
        g_along, g_across = 0.04, 0.04
        gb = _box(cx, cy, half, horiz)
        gx, gy = (g_along, g_across) if horiz else (g_across, g_along)
        cand.append(dict(rail=r_, size=sz, br=br, bg=bg, box=box,
                         gbox=(gb[0] - gx, gb[1] - gy, gb[2] + gx, gb[3] + gy)))
    def clash(a, b):
        return bool({a["br"], a["bg"]} & {b["br"], b["bg"]}) or _hit(a["gbox"], b["box"])
    for a in cand:
        a["n"] = sum(1 for b in cand if b is not a and clash(a, b))
    chosen, left, under = [], [], 0
    prio = {r: k for k, r in enumerate(FPGA_RAIL_ORDER)}
    live = list(cand)
    while live:
        live = [a for a in live if want.get((a["rail"], a["size"]))]
        if not live:
            break
        a = min(live, key=lambda a: (prio.get(a["rail"], 9) > 4, a["n"], prio.get(a["rail"], 9), a["br"]))
        ref = want[(a["rail"], a["size"])].pop(0)
        if put2(P, ref, {a["rail"]: (fx + a["br"][0], fy + a["br"][1]), "GND": (fx + a["bg"][0], fy + a["bg"][1])},
                side="B"):
            chosen.append(a["box"])
            under += 1
        live = [b for b in live if b is not a and not clash(a, b)]
    for (r_, sz), refs in want.items():
        left += [(r_, sz, ref) for ref in refs]
    left.sort(key=lambda t: (prio.get(t[0], 9), t[2]))
    # the rest in rows round the package on the bottom, nearest their rail's balls
    slots = []
    for d in (8.45, 9.5, 10.55, 11.6, 12.65, 13.7, 14.75):    # (the W, N and E rows in the end zones are refused below)
        for k in range(-6, 7):                           # (out to the corners: the end zones take the faces' middles)
            t = k * 1.95
            slots += [(t, d, True)] + ([(t, -d, True)] if d < 13 else [])
        for k in range(-12, 13):
            t = k * 1.0
            slots += [(-d, t, False), (d, t, False)] if d < 13 else []
    balls = {}
    for b, n in E.vias.items():
        balls.setdefault(n, []).append(E.balls[b][:2])
    others = other_bottom_boxes(P)
    # not in the W, N and E escapes' end zones (end_zones): the first routes found C1035/C1036 (x 32.55), C1016 and C1062
    # (y -22.95) walled in there and blocking the escape ends' vias; the south rows and the corners are free
    keep = keep + list(end_zones(P).values())
    # and not under a part on top either (their vias go through): the REFCLK pairs' DC blocks C135-C140 in the SerDes band
    others += [P.bbox(r) for r, pos in P.pos.items() if pos[3] == "F" and r != "U1001"
               and _hit(P.bbox(r), (fx - 14.0, fy - 14.0, fx + 14.0, fy + 14.0))]
    ring = 0
    for rail, size, ref in left:
        pts = balls.get(rail, [(0.0, 0.0)])
        best = None
        for (u, v, horiz) in slots:
            cx, cy = fx + u, fy + v
            half = half_court(P, ref)
            box = _box(cx, cy, half, horiz)
            if any(_hit(_box(cx, cy, half, horiz, 0.06), c) for c in chosen) or any(_hit(box, k) for k in keep):
                continue
            if any(_hit(_box(cx, cy, half, horiz, 0.3), o) for o in others):
                continue
            d = min(math.hypot(u - a, v - b) for a, b in pts)
            if best is None or d < best[0]:
                best = (d, cx, cy, horiz, box)
        if best is None:
            P.report.append("place_digital: no room by the FPGA for %s (%s)" % (ref, rail))
            continue
        _, cx, cy, horiz, box = best
        put_at(P, ref, cx, cy, 0 if horiz else 90, "B")
        chosen.append(box)
        ring += 1
    return under, ring


# ------------------------------------------------------------------------------------------------- hand placement
SERDES_CORRIDOR_W = 10.0          # either side of the FPGA's centre line, from its south courtyard to y 12.5: no part
TP_ROW_Y = 10.4                   # on the top (the SerDes pairs leave the south face on F.Cu)
# The FPGA's escape-end zones (2026-11-25, the digital-region helper): routes.exit_fans puts each W, N and E escape's
# end on a 0.3 mm via in one or two staggered rows 0.8-4 mm past the ends, a layer at a time, and the router starts
# every FPGA net there.  The first eight routes (build/route_first_pass_fails.txt) left about 90 ends without a via,
# each blocked by a part standing in that band (the eMMC's and the P2C clock's series parts, rule-placed pull-ups and
# capacitors on the FPGA's nets, the ring capacitors on the bottom): about 50 of the FPGA's nets were walled in at their
# escape.  So no part on either side from the ball field's bottom keep-out (7.9 mm from the centre) to EXIT_ZONE mm past
# the ends (9.5 mm), across the span of each face's ends and 1 mm more; the south face is the SerDes' (F.Cu only).
EXIT_ZONE = 4.0
BALL_KEEP = 7.9
FAN_KEEP = 3.0                    # (see hand_place: the SDRAM's and the PHY's fan-outs)


def end_zones(P):
    """{face: (x0, y0, x1, y1)} board mm, the W, N and E faces' escape-end zones (see EXIT_ZONE)."""
    import bga
    fx, fy = P.pos["U1001"][:2]
    span = {}
    for net, (L, x, y) in bga.exits(P).items():
        dx, dy = x - fx, y - fy
        if abs(dx) >= abs(dy):
            f, t = ("E" if dx > 0 else "W"), dy
        elif dy < 0:
            f, t = "N", dx
        else:
            continue
        lo, hi = span.get(f, (t, t))
        span[f] = (min(lo, t), max(hi, t))
    out, far = {}, bga.EXIT + EXIT_ZONE
    for f, (lo, hi) in span.items():
        lo, hi = lo - 1.0, hi + 1.0
        if f == "W":
            out[f] = (fx - far, fy + lo, fx - BALL_KEEP, fy + hi)
        elif f == "E":
            out[f] = (fx + BALL_KEEP, fy + lo, fx + far, fy + hi)
        else:
            out[f] = (fx + lo, fy - far, fx + hi, fy - BALL_KEEP)
    return out


def emmc_zones(P, depth=EXIT_ZONE):
    """The eMMC's escape-end zones (its ends 0.5 mm past the body, gen/bga.emmc_exits), as end_zones: per face the span
    of its ends and 1 mm more, from the body's edge to `depth` past the ends."""
    import bga
    if "U1505" not in P.pos:
        return {}
    ex, ey = P.pos["U1505"][:2]
    span = {}
    for net, (L, x, y) in bga.emmc_exits(P).items():
        dx, dy = x - ex, y - ey
        if abs(dx) >= abs(dy):
            f, t, e = ("E" if dx > 0 else "W"), y, x
        else:
            f, t, e = ("S" if dy > 0 else "N"), x, y
        lo, hi, ee = span.get(f, (t, t, e))
        span[f] = (min(lo, t), max(hi, t), e)
    out = {}
    for f, (lo, hi, e) in span.items():
        if f == "E":
            out[f] = (e - 0.5, lo - 1.0, e + depth, hi + 1.0)
        elif f == "W":
            out[f] = (e - depth, lo - 1.0, e + 0.5, hi + 1.0)
        elif f == "S":
            out[f] = (lo - 1.0, e - 0.5, hi + 1.0, e + depth)
        else:
            out[f] = (lo - 1.0, e - depth, hi + 1.0, e + 0.5)
    return out


def in_zones(P, refs=None):
    """The placed parts (either side) whose courtyards stand in an end zone: [(ref, face)]."""
    zs = end_zones(P)
    out = []
    for ref in (refs or list(P.pos)):
        if ref == "U1001" or ref not in P.pos:
            continue
        b = P.bbox(ref)
        for f, z in zs.items():
            if _hit(b, z):
                out.append((ref, f))
    return out


TP_NEAR = os.environ.get("DRONECHIRP_TP_NEAR", "1") == "1"
B6_SOUTH = os.environ.get("DRONECHIRP_B6_SOUTH", "1") == "1"   # (the layout rework agent: see the bank 6 parts in hand_place)
TP_KEEP_OUT = ("GND",)              # (the ground test pad stays in the row: the fills reach it anywhere)


# the zone-bound lines on bank 3's south-east corner (gen/fpga.py, 2026-11-26): their FPGA-end parts underneath
ZONE_B3 = ("PMCU_SCL", "PMCU_SDA", "PMCU_NRST", "ALERT_N", "TX_EN", "RX_SEL", "GNSS_EN", "MON_SEL", "PPS_GPSDO")
REFMON_TERM = ("R1420", "R1422", "R1424", "R1423", "C1427")


def se_corner(P, balls):
    """(layout agent 3, 2026-11-26) The parts that followed the zone-bound lines to bank 3 (gen/fpga.py's re-plan by
    direction), underneath by the E face's south end, on those lines' way south to the centre bridge (x 30-50):
    REF_MON's receiver termination (49.9 ohm each to the 20k/10k bias and its 100 nF) beside its balls L20/M20, then the
    pull-ups and pull-downs of the pMCU bus, ALERT_N, TX_EN and RX_SEL in a column below the corner (they were bank 6's
    B6_SOUTH column at the W face's SW corner).  spot_near keeps each clear of what is already there."""
    import placement as PL_
    keep = list(getattr(P, "planned_keep", []))
    fx, fy = P.pos["U1001"][:2]
    done = []
    if all(r in P.comps for r in REFMON_TERM) and P.pin_net.get(("U1001", "L20"), "").endswith("REF_MON_P"):
        # one upright row (rows(): a via's room off each pad end) past the E face's escape-via keep-out, between the
        # ring's C1067 and TP1001, both legs' 49.9 ohm side by side
        rows(P, list(REFMON_TERM), fx + 10.8, fy + 6.1, 5, 1.0, 0.0, side="B")
        done += [r for r in REFMON_TERM if r in P.pos]
    parts = set()
    for ball, v in balls.items():
        net = P.pin_net.get(("U1001", ball), "")
        if v.get("bank") != "3" or not net or net.split("/")[-1] not in ZONE_B3:
            continue
        for r, _ in P.nets[net]:
            if r != "U1001" and r[0] in "RC" and len(P.fp(r)["pads"]) == 2 and not P.comps[r]["dnp"] and r not in P.pos:
                parts.add(r)
    for k, ref in enumerate(sorted(parts, key=PL_.refkey)):
        if spot_near(P, ref, [(fx + 9.8, fy + 11.0 + 1.3 * k), (fx + 11.2, fy + 11.0 + 1.3 * k)], keep, r0=0.0,
                     r1=2.5, gap=0.1, rots=(90, 0)):
            done.append(ref)
    left = [r for r in list(REFMON_TERM) + sorted(parts) if r in P.comps and r not in P.pos]
    if left:
        grid(P, left, fx + 12.5, fy + 8.0, 6, 1.0, 2.05, side="B")
    P.report.append("place_digital: bank 3's south-east corner (the zone-bound lines' parts): " + " ".join(done)
                    + ("; by grid: " + " ".join(left) if left else ""))


def spot_near(P, ref, anchors, keep, r0=1.5, r1=9.0, gap=0.15, side="B", rots=(0,)):
    """The first free spot for `ref` on rings of r0-r1 mm round each anchor (board xy, in order): its courtyard clear of
    every part on `side` (and every through-hole part), the planned keep-outs on that side and the board's keep-outs,
    inside the digital region.  Places it and returns True."""
    import placement as PL_
    hw0, hh0 = half_court(P, ref)
    boxes = [P.bbox(r) for r, pos in P.pos.items() if r != ref and (pos[3] == side or P.fp(r)["tht"])]
    kb = [k[:4] for k in keep if len(k) < 5 or side in k[4]] + list(PL_.KEEPOUTS)
    for ax, ay in anchors:
        r = r0
        while r <= r1 + 1e-9:
            for k in range(24):
                a = 2 * math.pi * k / 24
                x, y = round(ax + r * math.cos(a), 2), round(ay + r * math.sin(a), 2)
                for rot in rots:
                    hw, hh = (hw0, hh0) if rot % 180 == 0 else (hh0, hw0)
                    if not (1.0 + hw <= x <= O.W - 1.0 - hw and O.DIG_Y0 + 1.0 + hh <= y <= 11.8 - hh):
                        continue
                    b = (x - hw - gap, y - hh - gap, x + hw + gap, y + hh + gap)
                    if any(_hit(b, o) for o in boxes) or any(_hit(b, o) for o in kb):
                        continue
                    put_at(P, ref, x, y, rot, side)
                    return True
            r += 0.5
    return False


def tp_near(P, t, keep, r0=2.0, r1=9.0, gap=0.15):
    """A spot on the bottom for test pad `t` beside its net's copper: rings of 2-9 mm round each placed pad of the net
    (the regulators', inductors' and beads' first, then any other's; for a spare FPGA ball, its escape's end), the first
    whose courtyard clears every bottom-side or through-hole part, the planned keep-outs on the bottom (the BGA's and
    the eMMC's via fields, their escape-end zones, the SDRAM's and PHY's fan-out bands), the board's keep-outs, and stays
    inside the digital region.  Returns True when placed."""
    import bga, placement as PL_
    net = P.pin_net.get((t, "1"), "")
    if not net or short(net) in TP_KEEP_OUT:
        return False
    hw, hh = half_court(P, t)
    anchors = []
    for r, n in P.nets.get(net, []):
        if r == t or r not in P.pos or r in ("U1001", "U1505") or r.startswith("TP"):
            continue
        grp = 0 if r.startswith(("L", "FB", "U", "Q")) else 1
        anchors.append((grp, P.pad_xy(r, n)))
    if not anchors:
        e = bga.exits(P).get(net)
        if e is None:
            return False
        fx, fy = P.pos["U1001"][:2]
        dx, dy = e[1] - fx, e[2] - fy
        n_ = math.hypot(dx, dy)
        anchors = [(0, (e[1] + dx / n_ * (EXIT_ZONE + 1.0), e[2] + dy / n_ * (EXIT_ZONE + 1.0)))]
    anchors.sort(key=lambda a: a[0])
    boxes = other_bottom_boxes(P)
    kb = [k[:4] for k in keep if len(k) < 5 or "B" in k[4]] + list(PL_.KEEPOUTS)
    x_lo, x_hi, y_lo, y_hi = 1.0 + hw, O.W - 1.0 - hw, O.DIG_Y0 + 1.0 + hh, 11.8 - hh
    for grp, (ax, ay) in anchors:
        r = r0
        while r <= r1 + 1e-9:
            for k in range(24):
                a = 2 * math.pi * k / 24
                x, y = round(ax + r * math.cos(a), 2), round(ay + r * math.sin(a), 2)
                if not (x_lo <= x <= x_hi and y_lo <= y <= y_hi):
                    continue
                b = (x - hw - gap, y - hh - gap, x + hw + gap, y + hh + gap)
                if any(_hit(b, o) for o in boxes) or any(_hit(b, o) for o in kb):
                    continue
                put_at(P, t, x, y, 0, "B")
                return True
            r += 0.5
    return False


def rx_blocks(P, fx, fy):
    """(layout agent 7's swap helper, 2026-11-26) DCU0's receive pairs' DC blocks side by side in their own lanes south of
    the FPGA, upright on top, as the REFCLK pairs' are.  Left to the rules, each pair's two blocks stood 22-26 mm apart
    (C734 at (30.4, 3.7), C735 at (39.5, 25.5); C834 (29.7, 5.9), C835 (47.1, 25.2): the router split every RX pair).
    The lanes leave the escapes' ends (y fy + 9.5) at x fx - 4.0 (RX0, Y5/Y6) and fx - 2.4 (RX1, Y7/Y8), with the FPGA
    decoupling's through vias on them (GND at (fx - 3.9, fy + 11.2), (fx - 2.4, fy + 11.9), (fx - 2.4, fy + 15.5)): so
    each pair opens to the blocks' 1.0 mm pitch round those vias, RX1's blocks straddling the last one's column 0.7 mm
    below it, RX0's in a second row 1.9 mm lower (the two pairs' blocks overlap in x by 0.12 mm).  RX1 leaves its blocks
    first, south-east to U811; RX0 runs on past them and follows.  P on the west in both, as the balls (straight)."""
    for ref, net, other, x, y in (("C834", "RX1_P", "G1_MUX_P", fx - 2.9, fy + 16.2),
                                  ("C835", "RX1_N", "G1_MUX_N", fx - 1.9, fy + 16.2),
                                  ("C734", "RX0_P", "G0_MUX_P", fx - 4.45, fy + 18.1),
                                  ("C735", "RX0_N", "G0_MUX_N", fx - 3.45, fy + 18.1)):
        put2(P, ref, {net: (x, y), other: (x, y + 1.0)})


def hand_place(P):
    """Called by gen/placement.Plan.auto() after the pod's hand placement and before the rules."""
    import bga
    fx, fy = P.pos["U1001"][:2]
    # ---- keep-outs: the BGA's via field on the bottom, the eMMC's, the SerDes band south of the FPGA (top) ----
    keep = list(getattr(P, "planned_keep", []))
    keep += bga.keepouts(P)
    if "U1505" in P.pos:
        keep += bga.emmc_keepouts(P)
    keep.append((fx - SERDES_CORRIDOR_W, fy + 9.8, fx + SERDES_CORRIDOR_W, 12.5, "F"))
    keep += [z + ("FB",) for z in end_zones(P).values()]      # the escapes' end zones, both sides (EXIT_ZONE)
    keep += [z + ("FB",) for z in emmc_zones(P).values()]     # and the eMMC's (its south and east faces)
    # the SDRAM's and the PHY's fan-outs (2026-11-25): no rule-placed part on either side within FAN_KEEP of their pins'
    # rows (gen/routes.fan puts the vias 0.8-4 mm past the pads; the placement's own FAN_BAND is 1.2 mm, top only).  The
    # first routes walled in the SDRAM's corner pins and the PHY's pins 21-29 among the decoupling the rules stood there.
    for chip, sides in (("U1002", "WE"), ("U1101", "WSE")):
        x0, y0, x1, y1 = P.bbox(chip)
        d = FAN_KEEP
        if "W" in sides:
            keep.append((x0 - d, y0, x0, y1, "FB"))
        if "E" in sides:
            keep.append((x1, y0, x1 + d, y1, "FB"))
        if "S" in sides:
            keep.append((x0, y1, x1, y1 + d, "FB"))
    P.planned_keep = keep
    # ---- parts the router's first trials found where no line could reach them (2026-11-25, board agent) ----
    # the LMK1D1204's AC-coupling pairs (U104 in the zone): the rules had put each pair's two blocks up to 36 mm apart.
    # Side by side at the FPGA end now, upright on top: REFCLK's and REFCLK1's 1.5 mm past their escapes in the SerDes
    # band (each pair opening from 0.36 mm to 1.1 mm round its blocks, in its own lane), P2C_CLK's in the free strip
    # west of the package where its pair turns north to bank 6 (P on the package's side: it turns in first, to G2)
    for ref, net, other, x in (("C135", "REFCLK_P", "Net-(U104-OUT0_P)", fx + 0.25),
                               ("C136", "REFCLK_N", "Net-(U104-OUT0_N)", fx + 1.35),
                               ("C139", "REFCLK1_P", "Net-(U104-OUT3_P)", fx + 6.65),
                               ("C140", "REFCLK1_N", "Net-(U104-OUT3_N)", fx + 7.75)):
        put2(P, ref, {net: (x, fy + 11.0), other: (x, fy + 12.0)})
    put2(P, "C137", {"P2C_CLK_P": (30.5, -4.0), "Net-(U104-OUT1_P)": (30.5, -3.0)})
    put2(P, "C138", {"P2C_CLK_N": (29.4, -4.0), "Net-(U104-OUT1_N)": (29.4, -3.0)})
    rx_blocks(P, fx, fy)
    # F9P A's PPS pull-down at its buffer's input in the cold end (the rules had put it 0.13 mm from J701's leg)
    put2(P, "R905", {"F9P_PPS_BUF": (9.97, 22.8), "GND": (8.95, 22.8)})
    # (the layout rework agent, 2026-11-26) the crystal's load capacitors underneath it, each on its own pin's via: the
    # rules hung them at U1202's pins 2-3 in the 2.5 mm strip between its north pins and the USB-C, where with R1203,
    # R1204 and TP1201 they boxed in +3V3_FTPHY, +1V8_FTDI and FT_OSCO in every c2/c3 seed (HANDOFF 8.4 job 4)
    if "Y1201" in P.pos:
        yx, yy = P.pad_xy("Y1201", "1"), P.pad_xy("Y1201", "3")
        put2(P, "C1214", {"FT_OSCI": yx, "GND": (yx[0], yx[1] + (1.0 if yx[1] > yy[1] else -1.0))}, side="B")
        put2(P, "C1215", {"FT_OSCO": yy, "GND": (yy[0], yy[1] + (1.0 if yy[1] > yx[1] else -1.0))}, side="B")
    # FT_RESET_N's test pad beside its pull-up (its line from U1202.14 had no way past the USB-C to (51, -74.8))
    put_at(P, "TP1201", 38.6, -70.0, 0, "F")
    # ---- the main and the heaters' LM76005s (one layout, the heaters' turned to stand up the right edge) ----
    lm76005(P, "U1303", "L1301", ("C1309", "C1310"), ("C1311", "C1312"), ("C1319", "C1320"), None, "C1315", "C1314",
            "R1307", "C1313", "R1309", "R1310", "C1316", "C1317", "R1308", "B5")
    lm76005(P, "U1313", "L1304", ("C1351", "C1352"), ("C1353", "C1354"), ("C1361", "C1362"), None, "C1357",
            "C1356", "R1345", "C1355", "R1347", "R1348", "C1358", "C1359", "R1346", "H5", compact=True)
    put_at(P, "C1318", 7.2, -54.4, 90)                 # the main one's 220 uF above its inductor, + pad down
    lx, ly = lp(P, "U1313", -15.41, -1.5)             # the heaters' 220 uF under their inductor's output pad
    put2(P, "C1360", {"+5V_HEAT_BUCK": (lx, ly + 4.4), "GND": (lx, ly + 9.8)})
    # the input: the shunt R1306 at the INA226's sense pins, the 4.7 uF pair at +VIN
    put2(P, "R1306", {"+VIN": (27.3, -51.0), "+VIN_BUCK": (30.25, -51.0)})
    put2(P, "C1306", {"+VIN": (32.4, -52.9), "GND": (32.4, -49.95)})
    # (the second underneath the first: beside it on top it stood in the SDRAM's west fan-out, at pins 1-4)
    put2(P, "C1307", {"+VIN": (32.4, -52.9), "GND": (32.4, -49.95)}, side="B")
    # ---- 3.3 V, 1.2 V, the LDOs ----
    lm61460(P)
    tlv62569(P)
    tps7a94(P, "U1307", "R1327", "C1342", "R1328", "R1329", "C1341", "C1343", "R1331", "+1V2_VCCA", "VA_FBPG", "VA_NR")
    tps7a94(P, "U1308", "R1332", "C1345", "R1333", "R1334", "C1344", "C1346", "R1335", "+2V5", "V25_FBPG", "V25_NR")
    # ---- the eMMC's decoupling on its vias, its 4.7 uFs beside it ----
    if "U1505" in P.pos:
        emmc_parts(P)
    # ---- the oscillator's parts under the river with it ----
    xo, yo = P.pos["X1001"][:2]
    put2(P, "C1013", {"+3V3": (xo - 2.65, yo + 0.82), "GND": (xo - 2.65, yo - 0.14)}, side="B")
    # ---- the main buck's PG divider (to the FPGA's M18 and the heaters' buck's EN) under its right corner ----
    put_local(P, "R1337", "U1303", {"BUCK5_PG": (2.0, 5.3), "ISNS_5V_BUCK": (3.02, 5.3)})
    put_local(P, "R1338", "U1303", {"BUCK5_PG": (2.0, 6.35), "GND": (3.02, 6.35)})
    # ---- the main mux's shunts and output capacitor (+5V_BUCK's 20 mohm from the buck, +5V's 20 mohm out) ----
    put2(P, "R1311", {"ISNS_5V_BUCK": (30.2, -38.675), "+5V_BUCK": (30.2, -35.725)})
    put2(P, "R1318", {"ISNS_5V": (27.8, -35.725), "+5V": (27.8, -38.675)})
    mx, my = P.pos["U1304"][:2]
    put2(P, "C1323", {"+5V_BUCK": (mx - 0.775, my), "GND": (mx + 0.775, my)}, side="B")    # under the mux
    # the heaters' shunt under their mux; the IMU's two 100 nF beside it
    put2(P, "R1344", {"ISNS_HEAT": (77.475, -12.4), "+5V_HEAT": (74.525, -12.4)})
    xi, yi = P.pos["U1416"][:2]                       # (underneath, beside its +3V3 pins 5 and 8)
    put2(P, "C1453", {"+3V3": (xi + 2.6, yi - 0.48), "GND": (xi + 2.6, yi + 0.48)}, side="B")
    put2(P, "C1454", {"+3V3": (xi + 3.6, yi - 0.48), "GND": (xi + 3.6, yi + 0.48)}, side="B")
    put2(P, "C1455", {"+3V3": (xi - 2.6, yi - 0.48), "GND": (xi - 2.6, yi + 0.48)}, side="B")
    # the EEPROM's 2.2k (DO to DATA) underneath it, between its pins 1 and 3 (the rules found no room by the FT2232H)
    ex_, ey_ = P.pos["U1203"][:2]
    put2(P, "R1208", {"EE_DO": (ex_, ey_ - 0.51), "EE_DATA": (ex_, ey_ + 0.51)}, side="B")
    # ---- the SDRAM's decoupling underneath its body (2026-11-25, the digital-region helper): the rules had stood the
    # 100 nF in front of its pins on top, in the fan-out of its pins on both sides (FAN_WHY: C1007/C1008 at pins 9-12,
    # C1011 and the PHY's C1113 at 37-41); now each at its supply pin's inward side as under_qfp lays the FT2232H's (a
    # TSOP's pins are on two sides only, so by hand), the 10 uF in the middle ----
    for ref, pin in (("C1005", "1"), ("C1006", "3"), ("C1007", "9"), ("C1008", "14"), ("C1009", "27"),
                     ("C1010", "43"), ("C1011", "49")):
        px, py = P.pad_xy("U1002", pin)
        k = 1.0 if px < P.pos["U1002"][0] else -1.0
        put2(P, ref, {"+3V3": (px + k * 2.3, py), "GND": (px + k * 3.26, py)}, side="B")
    sx, sy = P.pos["U1002"][:2]
    put2(P, "C1004", {"+3V3": (sx - 0.775, sy - 7.6), "GND": (sx + 0.775, sy - 7.6)}, side="B")
    # ---- the 25 MHz clock's series resistor beside the oscillator, underneath ----
    ox, oy = P.pad_xy("X1001", "3")                   # (its output pad, then on toward CLK25's escape end)
    put2(P, "R1021", {"CLK25_OSC": (ox, oy + 1.6), "CLK25": (ox, oy + 2.62)}, side="B")
    # ---- the south-west block underneath (2026-11-25, the digital-region helper): bank 6's and 8's FPGA-end parts out of
    # the W face's end zone (end_zones), in single upright rows 2.6 mm apart (rows()), on the bank 6 lines' way south
    # to the pod and by what they serve: row A' under the flash's body (its pull-ups, CCLK's), row A the P2C clock
    # pair's termination (49.9 ohm each to the 20k/10k bias, its 100 nF) under its DC blocks C137/C138 and REF_MON's
    # (the same, bank 6's G1/H2) beside it, then JTAG's pull-ups toward the Tag-Connect; row B the configuration
    # pull-ups and the F9P links' FPGA-side ones, row C the rest of the F9P links' (east of U1508 above) ----
    SW_Y = (-3.0, -0.4, 2.2, 4.8)
    rows(P, ["R1018", "R1019", "R1020", "R1011", "R1012"], 20.0, SW_Y[0], 5, 1.0, 0.0, side="B")
    # (layout agent 3, 2026-11-26: REF_MON left bank 6 for bank 3's L20/M20, gen/fpga.py; its termination C1427,
    # R1420-R1424 went with it to the E face, se_corner below.  Their five slots stay empty so the P2C termination
    # keeps its place under its DC blocks.)
    rows(P, ["R1007", "R1008", "R1009", "R1017", "R1016", "C1001", "R1015", "R1014"], 17.0, SW_Y[1], 13, 1.0, 0.0,
         side="B", skip=(3, 4, 5, 6, 7))
    rows(P, ["R1010", "R1004", "R1005", "R1006", "R1001", "R1002", "R1003",
             "R1539", "R1540", "R1538", "R1536", "R1537", "R1546"], 17.5, SW_Y[2], 13, 1.0, 0.0, side="B")
    rows(P, ["R1547", "R1545", "R1543", "R1544", "R1551", "R1550"], 24.0, SW_Y[3], 6, 1.0, 0.0, side="B")
    # ---- the FT2232H's series resistors underneath, at its pins: JTAG and configuration on its west edge, the UART
    # on its south edge (both the FPGA's way) ----
    # (2026-11-25, the digital-region helper: they stood under its pin rows, where neither pad had a via's room and
    # they took its fan-out's; now JTAG's and configuration's in an upright row underneath west of its fan-out, the
    # UART's underneath the SDRAM's north end, past its south fan-out, on their way to the FPGA's east face)
    rows(P, ["R1209", "R1210", "R1212", "R1211", "R1219", "R1217", "R1218"], 27.2, -66.6, 7, 1.0, 0.0, side="B")
    rows(P, ["R1213", "R1214", "R1215", "R1216"], 42.5, -50.6, 4, 1.0, 0.0, side="B")
    # ---- RGMII: TX's 22 ohm at the FPGA end (underneath, its north-east corner), RX's at the PHY end (under its RX pins)
    for k, (ref, a, b) in enumerate((("R1101", "ETH_TXC", "PHY_TXC"), ("R1102", "ETH_TX_CTL", "PHY_TX_CTL"),
                                     ("R1103", "ETH_TXD0", "PHY_TXD0"), ("R1104", "ETH_TXD1", "PHY_TXD1"),
                                     ("R1105", "ETH_TXD2", "PHY_TXD2"), ("R1106", "ETH_TXD3", "PHY_TXD3"))):
        x = 53.6 + 1.0 * k
        put2(P, ref, {a: (x, -23.89), b: (x, -24.91)}, side="B")
    for k, (ref, a, b) in enumerate((("R1112", "PHY_RXD3", "ETH_RXD3"), ("R1111", "PHY_RXD2", "ETH_RXD2"),
                                     ("R1110", "PHY_RXD1", "ETH_RXD1"), ("R1109", "PHY_RXD0", "ETH_RXD0"),
                                     ("R1108", "PHY_RX_CTL", "ETH_RX_CTL"), ("R1107", "PHY_RXC", "ETH_RXC"))):
        x = P.pos["U1101"][0] - 2.9 + 1.0 * k         # (2.6 mm past the pins' tips: room for the pins' fan-out vias)
        put2(P, ref, {a: (x, -44.71), b: (x, -43.69)})
    # ---- DCU1's TX2 test port: its DC blocks at the MMCX pins ----
    put2(P, "C1002", {"TX2_P": (53.6, 2.65), "TX2_MMCX_P": (53.6, 3.61)})
    put2(P, "C1003", {"TX2_N": (59.0, 2.65), "TX2_MMCX_N": (59.0, 3.61)})
    # ---- parts with no home yet from anyone: TRIG OUT (bank 7's A2: its MMCX and buffer) in the free top-left corner;
    # F9P B's connector at the right edge under the RJ45 if the RF helper has not placed it, its TCA4307 and TIMEPULSE
    # buffer beside it (else they stay by bank 6) ----
    if "J1401" in P.comps and "J1401" not in P.pos:
        put_at(P, "J1401", 6.0, -65.2, 0)
        put_at(P, "U1417", 6.0, -60.9, 0)
    if "J902" in P.comps and "J902" not in P.pos:
        put_at(P, "J902", 75.75, -50.4, 90)
        P.report.append("place_digital: J902 (F9P B) had no place: put at the right edge under the RJ45 (mouth out), "
                        "provisionally; its TCA4307 U1507 and TIMEPULSE buffer U1508 beside it")
    jx, jy = P.pos.get("J902", (0, 0))[:2]
    if 0 < jx and jy < 13:
        put_at(P, "U1507", 69.2, -54.8, 0)
        put_at(P, "U1508", 69.5, -50.5, 0)
    else:
        put_at(P, "U1507", 12.8, 8.0, 0)            # south-west with U1506, out of the W end zone
        put_at(P, "U1508", 20.5, 7.0, 0)
    # ---- the FT2232H's decoupling underneath it, at its supply pins (no exposed pad: the bottom is free) ----
    under_qfp(P, "U1202", [("C1202", "12"), ("C1203", "37"), ("C1204", "64"), ("C1206", "20", 1.0), ("C1207", "31", 2.0),
                           ("C1208", "42"), ("C1209", "50"), ("C1210", "56"), ("C1212", "4", 1.0), ("C1213", "9")])
    # its three bulk capacitors underneath beside it (west), each rail by a via
    # (under the body's middle, 2026-11-25: west of it they stood in its fan-out and were walled in)
    put2(P, "C1205", {"+3V3": (43.2, -62.175), "GND": (43.2, -60.625)}, side="B")
    put2(P, "C1211", {"+3V3_FTPHY": (44.8, -62.175), "GND": (44.8, -60.625)}, side="B")
    put2(P, "C1201", {"+1V8_FTDI": (43.5, -59.075), "GND": (43.5, -57.525)}, side="B")
    put2(P, "R1312", {"VBUS": (38.85, -69.6), "VBUS_S": (40.75, -69.6)}, side="B")   # VBUS's 50 mohm by the USBLC6
    # ---- the main mux's dividers, ILM and soft start round it; its input/output capacitors beside it ----
    # its OV2 and PR1 dividers underneath the two shunts (between their pads), out of the SDRAM's west fan-out
    put2(P, "R1315", {"VBUS_S": (27.39, -37.2), "MUX_OV2": (28.41, -37.2)}, side="B")
    put2(P, "R1316", {"MUX_OV2": (29.29, -37.2), "GND": (30.31, -37.2)}, side="B")
    put2(P, "R1313", {"+5V_BUCK": (27.39, -40.3), "MUX_PR1": (28.41, -40.3)}, side="B")
    put2(P, "R1314", {"MUX_PR1": (29.29, -40.3), "GND": (30.31, -40.3)}, side="B")
    put2(P, "R1317", {"MUX_ILM": (31.6, -40.0), "GND": (31.6, -41.02)}, side="B")   # (underneath, south-west of it: the
    put2(P, "C1321", {"MUX_SS": (32.6, -40.0), "GND": (32.6, -40.96)}, side="B")    # SDRAM's west pins fan to x 33.7)
    put2(P, "C1324", {"ISNS_5V": (30.85, -32.8), "GND": (32.75, -32.8)})
    put2(P, "C1322", {"VBUS_S": (31.025, -30.7), "GND": (32.575, -30.7)})
    # ---- the heaters' mux's parts: ILM and soft start over it, its dividers and output capacitor underneath ----
    put2(P, "R1343", {"HMUX_ILM": (76.0, -18.6), "GND": (77.02, -18.6)})
    put2(P, "C1347", {"HMUX_SS": (74.6, -18.6), "GND": (73.64, -18.6)}, side="B")
    grid(P, ["R1339", "R1340", "R1341", "R1342"], 74.5, -15.8, 4, 1.0, 0.0, side="B")
    put2(P, "C1348", {"ISNS_HEAT": (75.2, -13.6), "GND": (76.75, -13.6)}, side="B")
    # ---- the core rail's shunt under the core buck's inductor ----
    put2(P, "R1324", {"ISNS_1V2": (58.875, -12.6), "+1V2": (55.925, -12.6)}, side="B")
    # ---- the PHY's 1.0 V regulator inductor at its REG_OUT corner ----
    put2(P, "L1101", {"PHY_REG_OUT": (P.pos["U1101"][0] + 4.0, -46.2), "+1V0_PHY": (P.pos["U1101"][0] + 7.0, -46.2)})
    put2(P, "FB1101", {"+3V3": (56.7, -56.0), "+3V3_ETH": (59.3, -56.0)})   # +3V3_ETH's bead (the rules had it 35 mm off)
    # ---- (the configuration pull-ups and the flash's: the south-west block above) ----
    # ---- the microSD: ESD at its contacts, the pull-ups under them, its supply's capacitors and the card-detect
    # pull-up underneath; its series resistors (at the FPGA end) in a column underneath north-west of the package ----
    sx, sy = P.pos["J1501"][:2]
    for ref, pin in (("D1501", "5"), ("D1502", "3"), ("D1503", "7"), ("D1504", "8"), ("D1505", "1"), ("D1506", "2")):
        px, py = P.pad_xy("J1501", pin)
        sig = short(P.pin_net[("J1501", pin)])
        put2(P, ref, {sig: (px, py + 2.1), "GND": (px, py + 3.1)})
    for ref, pin in (("R1509", "3"), ("R1510", "7"), ("R1511", "8"), ("R1512", "1"), ("R1513", "2")):
        px, py = P.pad_xy("J1501", pin)
        sig = short(P.pin_net[("J1501", pin)])
        put2(P, ref, {sig: (px, py + 4.3), "SD_VDD": (px, py + 5.32)})
    vx, vy = P.pad_xy("J1501", "4")
    put2(P, "C1503", {"SD_VDD": (vx, vy + 2.1), "GND": (vx, vy + 3.06)}, side="B")
    put2(P, "C1502", {"SD_VDD": (vx, vy + 4.35), "GND": (vx, vy + 5.9)}, side="B")
    cdx, cdy = P.pad_xy("J1501", "9")
    put2(P, "R1502", {"SD_CD_N": (cdx, cdy + 1.7), "+3V3": (cdx, cdy + 2.72)}, side="B")
    put_at(P, "R1501", 14.6, -12.0, 0, "B")
    # (on top in the corner between the W and N faces' end zones, where SD_D0/CMD/D1 leave west and CLK/D2/D3 north;
    # the old column underneath at 1.0 mm left every card-side pad walled in)
    # (x 31.6 on: the eMMC's east escape ends at x 29.5 fan out to x 31, VDDI's at y -24.5)
    rows(P, ["R1506", "R1504", "R1505", "R1507"], 31.6, -25.0, 4, 1.0, 0.0)
    rows(P, ["R1508", "R1503"], 33.6, -27.6, 2, 1.0, 0.0)
    # ---- the eMMC: its series resistors (at the FPGA end) in two rows west of bank 7, its pull-ups underneath along
    # its south edge (where its data leave) ----
    # (2026-11-25, the digital-region helper: the series rows, two staggered single rows 2.6 mm apart on top, west of
    # the eMMC's south escape ends' fans and out of the W end zone, nothing under them; the pull-ups in one upright row
    # underneath the eMMC's south margin, between its ball field and its escape ends)
    rows(P, ["R1515", "R1516", "R1517", "R1518", "R1519", "R1520", "R1521", "R1522", "R1523", "R1524", "R1525"],
         16.7, -17.6, 6, 1.0, 2.6)
    rows(P, ["R1526", "R1527", "R1528", "R1529", "R1530", "R1531", "R1532"], 16.8, -21.4, 7, 1.0, 0.0, side="B")
    # (the row stops at x 23: the eMMC's south escapes run down x 23.5-26 on F.Cu and In2, where a via cannot go; the
    # last three and DS's pull-down on top, a third row under the series rows)
    rows(P, ["R1533", "R1534", "R1535", "R1514"], 17.2, -12.4, 4, 1.0, 0.0)
    # ---- the Cube's TELEM: ESD at its pins, the 100 ohm underneath at the same pins ----
    for ref, rref, pin in (("D1512", "R1555", "2"), ("D1513", "R1559", "3"), ("D1514", "R1560", "4"),
                           ("D1515", "R1557", "5")):
        px, py = P.pad_xy("J1502", pin)
        sig = short(P.pin_net[("J1502", pin)])
        put2(P, ref, {sig: (px + 1.95, py), "GND": (px + 2.95, py)})
        other = [n for n in nets_of(P, rref) if n != sig][0]
        put2(P, rref, {sig: (px + 1.95, py), other: (px + 2.97, py)}, side="B")
    # ---- REF_MON's receiver end (bank 6's G1/H2: the DC blocks, 49.9 ohm each to the 20k/10k bias and its 100 nF),
    # underneath beside the P2C termination; the F9P links' FPGA-side pull-ups, EN dividers and F9P B's TIMEPULSE parts
    # underneath by their TCA4307s ----
    # (REF_MON's FPGA end and the F9P links' pull-ups: the south-west block above; C1425/C1426 are the pod's)
    bx, by = P.pad_xy("U1508", "4")
    put2(P, "R1552", {"F9PB_PPS_OUT": (bx + 1.25, by), "PPS_F9P_B": (bx + 2.27, by)})   # F9P B's PPS, at U1508's output
    # ---- a home for the series parts on bank 6's lines that nobody has placed by now (the delay chip's and the pod's
    # control lines: the rules would put each midway to the pod, on top of this crowded west face): underneath, at the
    # FPGA end, in rows west of bank 6.  A part the RF helper places first keeps its place (grid skips placed parts). ----
    import json as _json
    _here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _balls = _json.load(open(os.path.join(_here, "build", "fpga_pins.json")))["balls"]
    PL = _pl()
    b6 = set()
    for ball, v in _balls.items():
        net = P.pin_net.get(("U1001", ball), "")
        if v.get("bank") != "6" or v.get("kind") != "io" or not net or net.startswith("unconnected") or PL.is_rail(net):
            continue
        for r, _ in P.nets[net]:
            if r != "U1001" and r[0] in "RC" and len(P.fp(r)["pads"]) == 2 and not P.comps[r]["dnp"] and r not in P.pos:
                b6.add(r)
    b6 = sorted(b6, key=PL.refkey)
    if B6_SOUTH:
        # (the layout rework agent, 2026-11-26) on their nets' way south, not 20 mm west: these are the pMCU bus's
        # pull-ups and TX_EN's and RX_SEL's parts, whose nets run on to the zone through the cold slot's centre bridge;
        # at x 10-15 each net left the W face westward and came back east and south across every westbound lane (in
        # pieces in every c2/c3 seed).  A column underneath at the W face's south-west corner, past its escape-end zone,
        # west of the SerDes corridor's ring capacitors; spot_near keeps each clear of what is already there.
        keep_b6 = list(getattr(P, "planned_keep", []))
        fx_, fy_ = P.pos["U1001"][:2]
        left = []
        for k, ref in enumerate(b6):
            if not spot_near(P, ref, [(fx_ - 9.8, fy_ + 13.6 + 1.3 * k), (fx_ - 11.2, fy_ + 13.6 + 1.3 * k)], keep_b6,
                             r0=0.0, r1=1.5, gap=0.1, rots=(90, 0)):
                left.append(ref)
        grid(P, left, 10.5, -8.2, 11, 1.0, 2.05, side="B")
    else:
        grid(P, b6, 10.5, -8.2, 11, 1.0, 2.05, side="B")
    if b6:
        P.report.append("place_digital: bank 6's unplaced series parts given a home underneath west of the package: "
                        + " ".join(b6))
    # the sensor bus's pull-ups (the heat sheet's), if no one has placed them: underneath by the INA226
    if "R534" in P.comps and "R534" not in P.pos:
        put2(P, "R534", {"SNS_SCL": (27.9, -44.4), "+3V3": (27.9, -43.38)}, side="B")
    if "R535" in P.comps and "R535" not in P.pos:
        put2(P, "R535", {"SNS_SDA": (28.9, -44.4), "+3V3": (28.9, -43.38)}, side="B")
    # ---- the FPGA's decoupling ----
    # (layout agent 3: the SE corner's parts after the decoupling, so the ring capacitors keep their spots)
    import placement as _PLs
    _keep = list(getattr(P, "planned_keep", []))
    if "R1436" in P.comps and "R1436" not in P.pos:
        # TRIG_OUT's 10 k down (it leaves A2 for the far end of the board): underneath by the NW corner; the rules had
        # stood it on top among the SD lines' series resistors R1503-R1508 (an overlap in every placement since 2026-11-26)
        fxa, fya = P.pad_xy("U1001", "A2")
        spot_near(P, "R1436", [(fxa - 1.6, fya - 2.6), (fxa - 2.6, fya - 2.6)], _keep, r0=0.0, r1=4.0, gap=0.1,
                  rots=(90, 0))
    under, ring = fpga_decaps(P)
    P.report.append("place_digital: the FPGA's decoupling: %d capacitors on its supply/ground via pairs, %d in the rows "
                    "round the package (all on the bottom)" % (under, ring))
    se_corner(P, _balls)
    # ---- the status LEDs at the top edge, their resistors under them ----
    leds = [("D1302", "R1349"), ("D1303", "R1350"), ("D1001", "R1013"), ("D1002", "R1022"), ("D1003", "R1023"),
            ("D1004", "R1024"), ("D1005", "R1025")]
    x = 27.4
    for d, r in leds:
        if d in P.comps:
            k, a = [short(P.pin_net[(d, n)]) for n in ("1", "2")]
            put2(P, d, {k: (x, TOP + 1.8), a: (x, TOP + 3.375)})
            rn = [n for n in nets_of(P, r) if n != a]
            if rn:
                put2(P, r, {a: (x, TOP + 5.0), rn[0]: (x, TOP + 6.02)})
        x += 1.75                    # (the routing agent, 2026-11-25: 1.55 mm overlapped the LEDs' silk outlines)
    put_at(P, "Q1001", 31.0, TOP + 9.0, 0)               # DONE's LED driver, under the LED row
    # ---- the test pads: a row on the bottom along the region's south edge ----
    tps = [t for t in ("TP1308", "TP1301", "TP1417", "TP1302", "TP1307", "TP1303", "TP1304", "TP1305", "TP1306",
                       "TP1421", "TP1422", "TP1418", "TP1419", "TP1420", "TP1412", "TP1413", "TP1414", "TP1415",
                       "TP1416", "TP1501", "TP1001", "TP1002", "TP1003", "TP1004") if t in P.comps and t not in P.pos]
    # (the layout rework agent, 2026-11-26; S3 via the coordinator) the core's two 22 uF bulk capacitors (+1V2: 0.19 ohm at
    # 56 kHz against Lattice's 48 mohm): on the bottom where the +1V2 island's arm leaves the package's east face through
    # rows K-N toward the core buck (gen/bga.islands), past the escape-end zone; at 56 kHz their place matters little
    fx_, fy_ = P.pos["U1001"][:2]
    for ref in ("C1086", "C1087"):
        if ref in P.comps:
            was = P.pos.pop(ref, None)                # (fpga_decaps had put them in its south ring, far from the core)
            if not spot_near(P, ref, [(fx_ + 14.5, fy_ + 0.6), (fx_ + 16.0, fy_ + 0.6)], keep, r0=0.0, r1=4.0, rots=(0, 90)):
                if was:
                    P.pos[ref] = was
                P.report.append("place_digital: no spot for %s by the +1V2 arm; kept where fpga_decaps put it" % ref)
    if TP_NEAR:
        # (the layout rework agent, 2026-11-26) each test pad beside its own net's copper (CLAUDE_PCB.md section 46: test
        # pads belong beside their sources): the row along y 10.4 pulled 18 rails 13-66 mm across the region (+VIN 61 mm
        # from U1301, +1V8_FTDI 66 mm, +1V0_PHY 58 mm), and the spare balls' 23-34 mm
        moved, row = [], []
        for t in tps:
            if tp_near(P, t, keep):
                moved.append(t)
            else:
                row.append(t)
        x = 8.6
        for t in row:
            put_at(P, t, x, TP_ROW_Y, 0, "B")
            x += 2.6
        P.report.append("place_digital: %d test pads beside their nets' copper (%s); %d in the row at y %.1f" % (
            len(moved), " ".join(moved), len(row), TP_ROW_Y))
    else:
        x = 8.6
        for t in tps:
            put_at(P, t, x, TP_ROW_Y, 0, "B")
            x += 2.6
        P.report.append("place_digital: %d test pads in a row on the bottom at y %.1f, x 8.6-%.1f" % (len(tps), TP_ROW_Y, x - 2.6))
    bad = in_zones(P)
    if bad:
        P.report.append("place_digital: placed by hand in the FPGA's escape-end zones: " +
                        " ".join("%s(%s)" % rf for rf in bad))


def emmc_parts(P):
    """The eMMC's supplies (VCC E6/F5/J10/K9 and VCCQ C6/M4/N4/P3/P5, both +3V3, decoupled apart): each 100 nF on the
    bottom across a supply via and a ground via; each 4.7 uF and VDDi's 1 uF beside the package."""
    import bga
    sites = bga.emmc_cap_sites(P)
    taken = set()
    for ref, balls in (("C1506", ("E6", "F5", "J10", "K9")), ("C1508", ("C6", "M4", "N4", "P3", "P5"))):
        for (ball, g, pr, pg) in sites:
            if ball in balls and ball not in taken and g not in taken:
                if put2(P, ref, {"+3V3": pr, "GND": pg}, side="B"):
                    taken |= {ball, g}
                break
    ex, ey = P.pos["U1505"][:2]
    put2(P, "C1505", {"+3V3": (ex - 4.8, ey - 0.775), "GND": (ex - 4.8, ey + 0.775)}, side="B")    # VCC's 4.7 uF
    put2(P, "C1507", {"+3V3": (ex + 4.8, ey - 2.775), "GND": (ex + 4.8, ey - 1.225)}, side="B")    # VCCQ's
    put2(P, "C1504", {"EMMC_VDDI": (ex + 4.22, ey + 2.25), "GND": (ex + 5.18, ey + 2.25)}, side="B")  # VDDi's 1 uF


# ------------------------------------------------------------------------------------------------- the chips' rotations
def rotscan(P, refs=("U1002", "U1202", "U1101")):
    """ECP5-2ADC-2DAC's pcb/rotscan.py: for each rotation of each chip, the sum over its signal pads of the distance to
    where the signal goes (an FPGA net: its planned escape's end, gen/bga.exits; any other: the nearest placed pad of
    the net).  Lower is better.  Returns {ref: [sum at 0, 90, 180, 270]}."""
    import bga
    PL = _pl()
    ex = bga.exits(P)
    out = {}
    for ref in refs:
        x, y, rot0, side = P.pos[ref]
        row = []
        for rot in (0, 90, 180, 270):
            tot = 0.0
            for num, (px, py, w, h) in P.fp(ref)["pads"].items():
                net = P.pin_net.get((ref, num), "")
                if not net or net.startswith("unconnected") or PL.is_rail(net):
                    continue
                qx, qy = PL.place_pt((px, py), (x, y, rot, side))
                if net in ex:
                    tot += math.hypot(qx - ex[net][1], qy - ex[net][2])
                    continue
                others = [P.pad_xy(r, n) for r, n in P.nets.get(net, []) if r != ref and r in P.pos]
                if others:
                    tot += min(math.hypot(qx - a, qy - b) for a, b in others)
            row.append(tot)
        out[ref] = row
    return out


if __name__ == "__main__":
    # python3 gen/place_digital.py [build/<placement>.json]: the rotation scan on the anchors, or on a placement
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import placement as PL, json
    P = PL.Plan()
    if len(sys.argv) > 1:
        for ref, pos in json.load(open(sys.argv[1]))["place"].items():
            if ref in P.comps:
                P.pos[ref] = tuple(pos)
    print("%-6s %7s  %7s  %7s  %7s   (mm, the sum over signal pads of the distance to where each goes)" % (
        "chip", "rot 0", "rot 90", "rot 180", "rot 270"))
    for ref, row in rotscan(P).items():
        best = min(range(4), key=lambda i: row[i])
        print("%-6s %s   now %d, best %d" % (ref, "  ".join("%7.0f" % v for v in row), P.pos[ref][2], 90 * best))
