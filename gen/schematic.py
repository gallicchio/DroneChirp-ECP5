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
    ("Power: drone input, 5 V, 3.3 V, the FPGA's rails, monitors", "power.kicad_sch", "A0", sch_power.build),
    ("Signal: clock, retiming, output chains", "signal.kicad_sch", "A0", sch_signal.build),
    ("GNSS: front ends, samplers, RX muxes", "gnss.kicad_sch", "A0", sch_gnss.build),
    ("Bands: the four-band filter banks and their switches", "bands.kicad_sch", "A0", sch_bands.build),
    ("Control: the pMCU, the pod's regulators, PPS", "control.kicad_sch", "A1", sch_control.build),
    ("Heaters and sensors", "heat.kicad_sch", "A2", sch_heat.build),
    ("Ethernet: RTL8211FI and RJ45", "eth.kicad_sch", "A1", sch_eth.build),
    ("USB: FT2232H, USB-C", "usb.kicad_sch", "A1", sch_usb.build),
    ("Telemetry: the fifth sampler, REF_MON, Vtune, detectors, sensors, TRIG OUT, test points", "telem.kicad_sch", "A0", sch_telem.build),
    ("Storage and links: microSD, eMMC, the ZED-F9Ps' I2C, the Cube Orange's TELEM", "io.kicad_sch", "A0", sch_io.build),
]


# The sheets redrawn with wires (docs/SCHEMATIC_STYLE.md; Schematic agent 2, from 2026-12-01).  On these a wire through a
# symbol or through text is an overlap, which fails the build; on the others it is only counted.
WIRED = {"heat.kicad_sch"}


def draw():
    """Draw the sheets, then the root: a row of sheet boxes, each pin with a short wire and a root label."""
    kisch.SYMS.load_library(os.path.join(HW, "lib", LIB + ".kicad_sym"), LIB)
    root = kisch.Sch(BI.NAME, BI.NAME + ".kicad_sch", paper="A0", title=BI.TITLE, rev=BI.REV, date=DATE,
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
    pins = [sheet_pins(s) for s in sheets]
    count = {}
    for pl in pins:
        for n in pl:
            count[n] = count.get(n, 0) + 1
    orphans = sorted(n for n, c in count.items() if c < 2)
    if orphans:
        raise SystemExit("hierarchical labels on only one sheet: %s" % orphans)
    shp = lambda s, n: s.hshapes.get(n, "bidirectional")
    top, x, w, gap = 50.8, 60.96, 55.88, 76.2
    row_h = 0
    for i, (s, pl) in enumerate(zip(sheets, pins)):
        if x + w > 1100:
            x, top = 60.96, top + row_h + 30.48
            row_h = 0
        h = 2.54 * (len(pl) + 2)
        root.sheet(x, top, w, h, SHEETS[i][0], SHEETS[i][1], i + 2,
                   pins=[(n, shp(s, n), "l", 2.54 * (k + 1)) for k, n in enumerate(pl)])
        for k, n in enumerate(pl):
            y = top + 2.54 * (k + 1)
            root.wire(x, y, x - 7.62, y)
            root.label(x - 7.62, y, n, justify="right bottom", size=1.0)
        row_h = max(row_h, h)
        x += w + gap
    root.text(60.96, top + row_h + 20, "DroneChirp-ECP5: the DroneChirp-TXR pod's circuits (signal, GNSS, bands, control, "
              "heaters) and an ECP5-5G with its memory, Ethernet and USB, powered from a drone.  Each net that crosses "
              "sheets is a root label beside every sheet box it touches.", size=1.5)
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
