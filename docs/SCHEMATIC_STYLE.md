# Schematic style: how the generators draw

The standard is `~/OpticsPCBs/CLAUDE_PCB.md` section 4; the worked example is `~/pcbs/ECP5-2ADC-2DAC`. This is the
generator's side, for both DroneChirp boards. The helpers named here are the last section of the pod's `gen/sch_util.py`.

## 1. The circuit does not change

A redraw moves symbols and wires. The netlist stays identical: `tools/netlist_same.py` compares it with the committed
`hardware/checks/netlist.net` (components with every field, nets by name as sets of ref.pin, library pins) and must
print `IDENTICAL`. `tools/sch_gates.sh --parity` runs it with ERC, `pin_audit`, `net_check` and KiCad's parity.
Three things move a netlist without moving a part, and the comparer catches each:

- **Reference numbers.** `U.nref()` numbers R, C, D, TP in drawing order. At the top of a block, reserve them in the
  old order with `U.take("R C R R")`, then draw in any order with `ref=`. Keep the order of the block calls in `build()`.
- **Pin 1 and pin 2 of a two-pin part.** `series()` puts pin 1 on the left, `down()` and `up()` on top. Turning a part
  round swaps its pins on their nets; turn it back (rot 270 for 90) rather than accept the difference.
- **Net names.** KiCad names a net by its strongest label: a local label beats a hierarchical one, and the root's
  beats a sheet's. A net keeps exactly one local label, on the sheet that named it before; a net that was named by
  its hierarchical label gets no local label. Symbol UUIDs do move (they hash the position); the board has no paths.

## 2. The page

- **Signal flow runs left to right**, as an expanded block diagram: source, each stage in order, output. Inputs enter
  at the left edge (hierarchical label, rot 180), outputs leave at the right (rot 0). One label per net per sheet.
- **Parallel copies are identical tiles** in a column (channel A above B, loop 1 above 2): one function draws them.
- **Control and feedback come in from above or below**: an interlock, a bus, a clock is a rail beside the tiles that
  turns into each one. Supplies come from the top (flags up), grounds go down. No flag or ground upside down.
- **Use the page.** A0 and A1 are fine. Leave the title block's corner (110 x 48 mm) and an 8 mm margin clear.

## 3. Wires, not names

- **Pins that meet on the sheet are joined by a wire.** `gen/schematic.py` prints, per sheet, the nets still joined
  by name (`--named` lists them). The target is 0; what remains has its reason beside it in the sheet's module.
- **A bus is a rail.** I2C, SPI, an enable or an interlock shared by several chips is one wire per line, entered once,
  running the length of the row; each chip reaches it with `U.tap(pin, x, y_rail)`, each tap in its own column.
- **A name names.** `U.name(x, y, net)` puts the net's name on its wire once, where the reader first meets it, always
  justified "bottom": KiCad ignores "top" on a label and draws the text through the wire.
- **Straps.** Pins tied high share one column up to one flag; pins tied low share one column down to one ground.
- **Decoupling and bias sit at the pin** (`U.decouple(pin, ...)`). Series parts lie on the line; shunts hang from it.
- **No wire through a symbol or through text.** `U.wire_faults()` reports each one as an overlap.
- **No crossing a symbol could remove.** When a part meets its neighbours in two pin orders (the bank's two PE42540s:
  each row's throws are reversed between them), draw the one symbol in two body styles (`gen/symbols.pe42540`,
  `part(..., style=2)`; kisch writes `(convert 2)`). A second symbol would change the part's library name in the netlist.
- **Nest what must loop.** Lines that leave a block and come back (out to the bank and back) enter in the reverse
  order they left, so the loops nest and none crosses.

## 4. Text

- **Reference and value on separate grid rows.** kisch snaps every anchor to 1.27 mm; two fields on one anchor touch.
  `series()`: reference at y - 5.08, value at y - 3.81 (below: + 3.81, + 5.08). Standing parts: y - 1.27 and y.
- **Sizes.** Sheet title 3.0 bold; block titles 1.6 to 2.5 bold; references, values, net names and notes 1.27 (1.0
  only in a dense ladder); what is on a node ("0-0.40 V", "PWM, 3.3 V") 1.0, beside the node.
- **Notes** go through `U.note()`, which finds clear paper near the place asked for: 50 to 70 columns, beside the
  block. Each IC's note opens with what the part is ("74LVC1G08 AND gate: ..."), then how it is used here. A note
  that says what a line does in reset is checked against the netlist: a pull the note relies on must be a part.
- **A chip's value** moves off its ground pin (`val_at=`). **A mirrored symbol** (`mirror="y"`) has its reference
  hung below its anchor and its value stood above it (a kisch fault): give both explicit anchors, four rows apart.
- **Pin names inside a symbol must not print over each other.** In `gen/symbols.py` add an empty row above and below
  the side pins (they stay where they were), or move the bottom pins with `bottom_x`; rebuild only the symbol library.
- **KiCad's justify has no "center"**: `justify="bottom"` centres. A sheet with "center" in it does not load, and
  kicad-cli says only "Failed to load schematic": then every pin on the sheet reads as unconnected.

## 5. The top sheet

A block diagram (`gen/schematic.draw`): sheet symbols in signal-flow order, every net between sheets one straight wire
between facing pins at the same height, in captioned bundles (`BUNDLES`); a net no bundle lists is drawn in a last one,
so nothing drops off. Pins sit on the side their wires leave by; a pin on a box's top or bottom runs its name through
the sheet's own name. A root label only where the root named the net before (section 1).

## 6. Working loop

1. Read the sheet's old render and its part list by net (`tools/netlist_same.py --parts`: ref, value, pin=net); lay
   the blocks out as a block diagram; pick the rails; write constants for rows and columns.
2. Redraw one function at a time. After each: `python3 gen/schematic.py` (0 touches, 0 net problems, 0 overlaps),
   `tools/sch_gates.sh` (ERC 0, IDENTICAL, pin_audit PASS, net_check with every path ok).
3. `tools/sch_pages.sh` writes `docs/images/sch/<sheet>.png` and the PDF. Crop to 150 dpi and look: the checks do not
   see a value hidden behind a pin number or a flag crowding a wire. Fix, repeat.
4. `tools/sch_gates.sh --parity` before reporting. Say which `hardware/*.kicad_sch` changed: KiCad must reload them.
5. Several sheets at once: each in a private copy of `gen/`, `tools/`, `hardware/` with no `.git` (`BASE_NET=` names
   the baseline), one sheet module an agent, the shared helpers frozen; merge by copying the module back.
