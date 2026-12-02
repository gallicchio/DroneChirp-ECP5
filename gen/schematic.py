#!/usr/bin/env python3
"""Draw the schematic: a root sheet that is the block diagram, and the sheets.

    python3 gen/schematic.py        writes hardware/DroneChirp-ECP5.kicad_sch and the sheets

DroneChirp-ECP5: the pod's five sheets (signal, control, heaters, bands, GNSS) and four from the board around them
(the FPGA, power, Ethernet, USB).  The sheets meet on the root through hierarchical sheet pins: each sheet's box
carries its pins on its left edge, each pin a short wire to a root label of its net's name, so every net that crosses
sheets is named once on the root, beside every sheet it touches.  Power nets are global flags.
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
import kisch
from parts import LIB
import board_info as BI
import sch_util as U
import sch_signal
import sch_control
import sch_heat
import sch_bands
import sch_gnss
import sch_fpga
import sch_power
import sch_eth
import sch_usb
import sch_telem
import sch_io

HW = BI.HW
# the title blocks carry the day the sheets were drawn (the coordinator, 2026-12-01); DRONECHIRP_DATE=YYYY-MM-DD pins it
import datetime
DATE = os.environ.get("DRONECHIRP_DATE") or datetime.date.today().isoformat()


def company():
    return BI.AUTHORS


def sheet_pins(s):
    """The hierarchical labels a drawn sheet carries: [(name, shape)], each name once, in drawing order."""
    seen, out = set(), []
    for (x, y, name, kind) in s.labelpts:
        if kind == "hlabel" and name not in seen:
            seen.add(name)
            out.append(name)
    return out


SHEETS = [
    ("FPGA: ECP5-5G, SDRAM, flash, configuration", "fpga.kicad_sch", "A0", sch_fpga.build),
    ("Power: drone input, 5 V, 3.3 V, the FPGA's rails, monitors", "power.kicad_sch", "A1", sch_power.build),
    ("Signal: clock, retiming, output chains", "signal.kicad_sch", "A0", sch_signal.build),
    ("GNSS: front ends, samplers, RX muxes", "gnss.kicad_sch", "A0", sch_gnss.build),
    ("Bands: the four-band filter banks and their switches", "bands.kicad_sch", "A1", sch_bands.build),
    ("Control: the pMCU, the pod's regulators, PPS", "control.kicad_sch", "A1", sch_control.build),
    ("Heaters and sensors", "heat.kicad_sch", "A2", sch_heat.build),
    ("Ethernet: RTL8211FI and RJ45", "eth.kicad_sch", "A3", sch_eth.build),
    ("USB: FT2232H, USB-C", "usb.kicad_sch", "A2", sch_usb.build),
    ("Telemetry: the fifth sampler, REF_MON, Vtune, detectors, sensors, TRIG OUT, test points", "telem.kicad_sch", "A0", sch_telem.build),
    ("Storage and links: microSD, eMMC, the ZED-F9Ps' I2C, the Cube Orange's TELEM", "io.kicad_sch", "A2", sch_io.build),
]


# The sheets redrawn with wires (docs/SCHEMATIC_STYLE.md; Schematic agent 2, from 2026-12-01).  On these a wire through a
# symbol or through text is an overlap, which fails the build; on the others it is only counted.
WIRED = {"heat.kicad_sch", "bands.kicad_sch", "eth.kicad_sch", "usb.kicad_sch", "io.kicad_sch", "power.kicad_sch"}


# ---- the top sheet: a block diagram of wired sheet symbols (docs/SCHEMATIC_STYLE.md section 5) ------------------------
# Four columns in signal-flow order: the FPGA's own peripherals; the FPGA; the transmitter (signal, its telemetry, the
# GNSS receiver); the pod's control side (the filter bank's switches, the pMCU and regulators, the heaters).  Each net
# between two sheets in neighbouring columns is one straight wire between facing pins where the two boxes overlap; every
# other net runs out of its pins into the channel between the columns, along its own vertical track there, and over
# the top of the page on its own street to its other channels.  No net is joined by name: each carries one root label,
# the name it had before (every net between sheets was named on the root; docs/SCHEMATIC_STYLE.md section 1).
COLUMNS = [["io", "eth", "usb", "power"], ["fpga"], ["signal", "telem", "gnss"], ["bands", "control", "heat"]]
CAPTION = {
    "io": "microSD, eMMC, the ZED-F9Ps' I2C, the Cube's TELEM",
    "eth": "RTL8211FI PHY and the RJ45",
    "usb": "FT2232H: JTAG and the console; the USB-C",
    "power": "drone input, 5 V, 3.3 V, the FPGA's rails, monitors",
    "fpga": "ECP5-5G, SDRAM, flash, configuration, watchdog",
    "signal": "REF IN, PLL, delay, fanout; flip-flops to OUT A / OUT B",
    "telem": "the fifth sampler, REF_MON, detectors, sensors, TRIG OUT",
    "gnss": "two L1 front ends, samplers, RX muxes",
    "bands": "each channel's four filter rows and switches",
    "control": "the pMCU, the pod's regulators, PPS IN",
    "heat": "four heater loops, eight thermometers",
}
PITCH = 2.54
BOX_W = 68.58
GAP_Y = 17.78                     # between boxes in a column
SLACK = 1.4                       # a box's pin rows per pin on its busier side: room for wires that cross the channel
TRACK0 = 10.16                    # a channel's first track from the left column's boxes


def block_diagram(root, S, P, every):
    col = {k: c for c, ks in enumerate(COLUMNS) for k in ks}
    missing = [k for k in P if k not in col]
    assert not missing, "sheets with no column on the top sheet: %s" % missing
    shp = lambda k, n: S[k].hshapes.get(n, "bidirectional")
    # each member's side: toward the other members (the left column's boxes face right, the right column's left)
    def side(k, n):
        c = col[k]
        others = [col[o] for o in every[n] if o != k]
        right = sum(1 for o in others if o > c) + (0.5 if any(o == c for o in others) and c < len(COLUMNS) - 1 else 0)
        left = sum(1 for o in others if o < c) + (0.5 if any(o == c for o in others) and c == len(COLUMNS) - 1 else 0)
        if c == 0:
            return "r"
        if c == len(COLUMNS) - 1:
            return "l"
        return "r" if right >= left else "l"
    sides = {(k, n): side(k, n) for n, ks in every.items() for k in ks}
    count = {}
    for (k, n), sd in sides.items():
        count[(k, sd)] = count.get((k, sd), 0) + 1
    # boxes: each tall enough for its busier side, stacked in its column
    channels = len(COLUMNS) - 1
    # a channel's width: its tracks, counted below once the straight wires are known; first a generous guess
    # the streets run above the boxes, one a net whose pins face more than one channel
    chan0 = lambda k, sd: col[k] if sd == "r" else col[k] - 1
    n_streets = sum(1 for n, ks in every.items() if len({chan0(k, sides[(k, n)]) for k in ks}) > 1)
    top = 50.8 + PITCH * (n_streets + 4)
    geo = {}
    xcol = []
    x = 30.48
    for c, ks in enumerate(COLUMNS):
        xcol.append(x)
        y = top
        for k in ks:
            # SLACK rows a pin on the busier side: a channel's pins of both sides share a height only where their wires do not
            h = PITCH * (round(SLACK * max(count.get((k, "l"), 0), count.get((k, "r"), 0))) + 4)
            geo[k] = [x, y, BOX_W, h]
            y += h + GAP_Y
        x += BOX_W + 0                # set again after the tracks are counted
    # a column of one box (the FPGA) stands the height of the tallest column, so it faces every box beside it
    tallest = max(geo[ks[-1]][1] + geo[ks[-1]][3] for ks in COLUMNS) - top
    for ks in COLUMNS:
        if len(ks) == 1:
            geo[ks[0]][3] = round(tallest / PITCH) * PITCH
    # the straight wires: two members, neighbouring columns, facing sides, the boxes overlapping
    used = {}                          # (k, side) -> set of y slots
    chan_y = {g: set() for g in range(channels)}        # y slots a channel's trunk pins hold (either side)
    straight, trunked = {}, []
    def slots(k):
        x0, y0, w, h = geo[k]
        return [round(y0 + PITCH * i, 2) for i in range(2, int(h / PITCH) - 0)]
    for n, ks in sorted(every.items()):
        if len(ks) == 2 and abs(col[ks[0]] - col[ks[1]]) == 1:
            a, b = sorted(ks, key=lambda k: col[k])
            if sides[(a, n)] == "r" and sides[(b, n)] == "l":
                straight[n] = (a, b)
                continue
        trunked.append(n)
    # assign the straight wires' heights: the overlap of the two boxes, the first slot free on both
    order = sorted(straight, key=lambda n: (col[straight[n][0]], straight[n][0], straight[n][1], n))
    pin_y = {}
    for n in order:
        a, b = straight[n]
        sa = set(slots(a)) & set(slots(b))
        free = [y for y in sorted(sa) if y not in used.get((a, "r"), set()) and y not in used.get((b, "l"), set())]
        if not free:
            del straight[n]
            trunked.append(n)
            continue
        y = free[0]
        used.setdefault((a, "r"), set()).add(y)
        used.setdefault((b, "l"), set()).add(y)
        pin_y[(a, n)] = pin_y[(b, n)] = y
        chan_y[col[a]].add(y)
    # the tracks first: one per trunked net per channel it touches, ordered by where the net's boxes stand, so the
    # pins can then share a height across a channel wherever their wires do not overlap
    def chan_of(k, sd):
        return col[k] if sd == "r" else col[k] - 1
    mid = lambda k: geo[k][1] + geo[k][3] / 2
    tracks = {g: [] for g in range(channels)}
    for n in trunked:
        for g in sorted({chan_of(k, sides[(k, n)]) for k in every[n]}):
            tracks[g].append(n)
    for g in range(channels):
        tracks[g].sort(key=lambda n: (sum(mid(k) for k in every[n]) / len(every[n]), n))
    width = {g: TRACK0 * 2 + PITCH * len(tracks[g]) + 30.48 for g in range(channels)}
    x = 30.48
    for c, ks in enumerate(COLUMNS):
        for k in ks:
            geo[k][0] = x
        if c < channels:
            x += BOX_W + width[c]
    track_x = {(g, n): round(geo[COLUMNS[g][0]][0] + BOX_W + TRACK0 + PITCH * i, 2) for g in range(channels)
               for i, n in enumerate(tracks[g])}
    # the pins: a straight wire holds its height across the whole channel; a pin's wire holds its stretch from the box
    # to its track, and two stretches at one height may not overlap
    held = {g: {} for g in range(channels)}             # y -> [(x0, x1)]
    for n, (a, b) in straight.items():
        held[col[a]].setdefault(pin_y[(a, n)], []).append((-1e9, 1e9))
    for g in range(channels):
        for n in tracks[g]:
            xt = track_x[(g, n)]
            for k in sorted((k for k in every[n] if chan_of(k, sides[(k, n)]) == g), key=lambda k: geo[k][1]):
                sd = sides[(k, n)]
                xb = geo[k][0] + (BOX_W if sd == "r" else 0)
                lo, hi = min(xb, xt), max(xb, xt)
                ok = lambda y: y not in used.get((k, sd), set()) and all(hi < a0 - 0.1 or lo > a1 + 0.1 for a0, a1 in held[g].get(y, []))
                free = [y for y in slots(k) if ok(y)]
                assert free, "no free pin slot on %s's %s side for %s" % (k, sd, n)
                y = free[0]
                used.setdefault((k, sd), set()).add(y)
                held[g].setdefault(y, []).append((lo, hi))
                pin_y[(k, n)] = y
    # the streets: one per net that spans channels, over the top of the page
    multi = [n for n in trunked if len({chan_of(k, sides[(k, n)]) for k in every[n]}) > 1]
    street = {n: top - 12.7 - PITCH * i for i, n in enumerate(sorted(multi, key=lambda n: min(track_x[(g, n)] for g in range(channels) if (g, n) in track_x)))}
    # the boxes and their pins
    for k, (x0, y0, w, h) in geo.items():
        pins = [(n, shp(k, n), sides[(k, n)], pin_y[(k, n)] - y0) for n in P[k]]
        page = [i for i, s_ in enumerate(SHEETS) if s_[1] == k + ".kicad_sch"][0] + 2
        root.sheet(x0, y0, w, h, SHEETS[page - 2][0], SHEETS[page - 2][1], page, pins=pins)
        root.text(x0, y0 - 5.08, CAPTION.get(k, ""), size=1.27)
    # the wires
    named = set()
    def name_once(n, x, y, right=True):
        if n in named:
            return
        named.add(n)
        root.label(x, y, n, size=1.0, justify="left bottom" if right else "right bottom")
    for n, (a, b) in straight.items():
        y = pin_y[(a, n)]
        xa, xb = geo[a][0] + BOX_W, geo[b][0]
        root.wire(xa, y, xb, y)
        name_once(n, xa + 2.54, y)
    for n in trunked:
        ends = {}
        for k in every[n]:
            sd = sides[(k, n)]
            g = chan_of(k, sd)
            xt = track_x[(g, n)]
            y = pin_y[(k, n)]
            xp = geo[k][0] + (BOX_W if sd == "r" else 0)
            root.wire(xp, y, xt, y)
            if sd == "r":
                name_once(n, xp + 2.54, y)
            else:
                name_once(n, xp - 2.54, y, right=False)
            ends.setdefault(g, []).append(y)
        for g, ys in ends.items():
            xt = track_x[(g, n)]
            lo, hi = min(ys), max(ys)
            if n in street:
                lo = street[n]
            if hi > lo:
                root.wire(xt, lo, xt, hi)
            for y in ys:
                if lo < y < hi:
                    root.junction(xt, y)
        if n in street:
            xs = sorted(track_x[(g, n)] for g in ends)
            root.wire(xs[0], street[n], xs[-1], street[n])
            for x_ in xs[1:-1]:
                root.junction(x_, street[n])
    for g in range(channels):
        if tracks[g]:
            xg = geo[COLUMNS[g][0]][0] + BOX_W
            root.text(xg + TRACK0, top - 5.08, "", size=1.0)
    root.text(20.32, 30.48, "The block diagram.  Each box is a sheet, and every signal that crosses between sheets is a wire here, named "
              "once: straight across where two boxes face each other, otherwise along its own track in the channel between "
              "the columns and over the top.", size=1.5)
    root.text(20.32, 34.29, "Left to right: the FPGA's peripherals, the FPGA, the transmitter (signal chain, telemetry, GNSS "
              "receiver), the pod's control side.  Supply rails are power symbols on every sheet.", size=1.5)
    return geo


def draw():
    """Draw the sheets, then the root: a row of sheet boxes, each pin with a short wire and a root label."""
    kisch.SYMS.load_library(os.path.join(HW, "lib", LIB + ".kicad_sym"), LIB)
    root = kisch.Sch(BI.NAME, BI.NAME + ".kicad_sch", paper="A1", title=BI.TITLE, rev=BI.REV, date=DATE,
                     company=company(), comments=["Made by gen/schematic.py from gen/parts.py and the sim/ scripts", BI.LICENCE, "https://" + BI.URL])
    root.text(17.78, 21.59, "%s: %s" % (BI.TITLE, BI.TAGLINE), size=3.0, bold=True)
    sheets = []
    U.WIRED = WIRED
    for i, (name, fn, paper, build) in enumerate(SHEETS):
        s = kisch.Sch(BI.NAME, fn, paper=paper, title="%s: %s" % (BI.TITLE, name.lower()), rev=BI.REV, date=DATE,
                      company=company(), comments=["Made by gen/%s.py" % build.__module__, BI.LICENCE, "https://" + BI.URL],
                      root=root.uuid, sheet_box_uuid=kisch.uuid_for(BI.NAME, "sheetbox", fn))
        build(s)
        for line in U.flush_notes(s):
            print(line)
        sheets.append(s)
    P = {s.filename[:-len(".kicad_sch")]: sheet_pins(s) for s in sheets}
    every = {}
    for k, pl in P.items():
        for n in pl:
            every.setdefault(n, []).append(k)
    orphans = sorted(n for n, ks in every.items() if len(ks) < 2)
    if orphans:
        raise SystemExit("hierarchical labels on only one sheet: %s" % orphans)
    block_diagram(root, {s.filename[:-len(".kicad_sch")]: s for s in sheets}, P, every)
    return root, sheets


def main():
    root, sheets = draw()
    import json
    os.makedirs(os.path.join(HW, "checks"), exist_ok=True)
    json.dump(dict(sorted(U.ROLES.items())), open(os.path.join(HW, "checks", "roles.json"), "w"), indent=1)
    bad = 0
    for s in [root] + sheets:
        touches, nets, over = s.touches(), s.nets(), s.overlaps()
        faults = U.wire_faults(s)
        if s.filename in WIRED:                      # a redrawn sheet: a wire through a symbol or through text fails
            over += faults
        named = U.joined_by_name(s)
        n_lab = sum(1 for l in s.labelpts if l[3] == "label")
        n_wire = len(s._segs)
        out = s.save(HW, is_root=(s is root))
        print("%-28s %3d accidental touches, %3d net problems, %3d overlaps; %3d labels, %3d wires, %3d nets joined by name%s"
              % (os.path.relpath(out, ROOT), len(touches), len(nets), len(over), n_lab, n_wire, len(named),
                 "" if s.filename in WIRED else "   (not redrawn yet: %d wire faults)" % len(faults)))
        if named and "--named" in sys.argv:
            print("     joined by name: " + ", ".join("%s (%d)" % kv for kv in sorted(named.items())))
        for m in (touches + nets + over)[:80]:
            g = re.search(r"wire \(([-\d.]+),([-\d.]+)\)-\(([-\d.]+),([-\d.]+)\)", m)
            origin = ""
            if g:
                key = tuple(round(float(v), 1) for v in g.groups())
                for k, v in U.WIRE_ORIGIN.items():
                    if all(abs(a - b) < 0.11 for a, b in zip(k, key)):
                        origin = "   <- " + v
                        break
            print("    ", m + origin)
        bad += len(touches) + len(nets) + len(over)
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        rc = main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        rc = 2
    sys.exit(rc)
