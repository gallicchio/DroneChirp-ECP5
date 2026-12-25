# route_onenet: single nets through finished copper

These scripts closed this board on 2026-12-24: 21 nets open to none in about two hours, after the open-source router KiCadRoutingTools had taken it from 103
to 21. The idea is ECP5-white-rabbit's `tools/onenet.py`; this version knows five free layers, this board's net classes, the jacks' launch voids and the pours.

- **`one.py`** holds the board as shapes. `join(net)` finds the cheapest way for one net (A* on a 0.05 mm grid, in `maze.cpp`). `push(nets)` may lay a net over
  loose slow neighbours: those are lifted and laid again, each at a rising price, until nothing is open.
- **What it never moves:** pads, locked copper, supplies wider than 0.21 mm, and the RF, DIFF, USB and Core classes.
- **Speed decides.** With one state for each cell and layer, and each pour filled by scan lines, a long net takes 1 to 3 s. The first version kept eight
  directions for each cell and took minutes; the board stayed open with it.

## Use

Work in a folder outside git that holds `t/`; start `judge.sh` there, and the routing scripts from a folder beside `t/`. Compile once: `g++ -O2 -o maze maze.cpp`, beside `one.py`. `one.py` needs numpy and shapely; `apply1.py`, `dump1.py`,
`netin.py` and `edge.py` need KiCad's Python (`KICAD_PYTHON`), `refill.sh` KiCad 10's `kicad-cli` (`KICAD_CLI`).

| step | command | gives |
|---|---|---|
| fill, check, dump | `judge.sh NAME` for `t/NAME.kicad_pcb` | `judge/NAME.txt` (open nets, faults), `t/NAME.json` |
| last pass | `final_pass.py NAME OUT` | `t/OUT.ch.json`: dead copper off, faults lifted and laid again, islands tied |
| ground vias | `stitch.py NAME CH OUT` | vias in exposed pads, beside fast vias, beside ground pads |
| lay the changes | `apply1.py IN.kicad_pcb OUT.ch.json OUT.kicad_pcb` | the next board; judge it again |
| a new netlist | `netin.py IN.kicad_pcb NETLIST PLACES.json CH.json OUT.kicad_pcb` | parts added or moved, nets, values and fields brought up to it |
| wide supplies | `power_paths_2026-12-24.py NAME OUT` | pours (`t/OUT.zones.json`), rows of vias at their ends, and the signals laid again round them (`t/OUT.ch.json`) |
| lay pours | `apply_pours.py IN.kicad_pcb OUT.ch.json OUT.zones.json OUT.kicad_pcb` | lines, vias and pours in one step; then judge |
| one branch | `power_branch_2026-12-24.py NAME OUT` | the same for the USB branch to the heaters' switch |
| ground after a fill | `tie_filled.py NAME OUT` | a via for each ground pad the new pours cut off, read from the filled board |
| places | `add_parts.py`, `move_parts.py` | a place near a pin for a small part, its joints and its ground via |

`final_pass.py`, `add_parts.py`, `move_parts.py`, `switch.py`, `power_paths_2026-12-24.py`, `power_branch_2026-12-24.py` and `b8666_land.py` name this board's nets and places of that evening. They are a record and an example, not a general tool.

**Always judge the filled board.** The router's own picture of the pours is the last fill's: a new line can cut a pour, and a ground via can land in a slot.
Both happened here, and only KiCad's check after the refill showed them.

**An open net closed by a thin line is not closed.** This router joined 3 A supplies with 0.13 mm lines, and KiCad called the board whole. Run `tools/route_power_paths.py`
(in `tools/route_gates.sh`) before you call a copy finished.

**A new via can change its net.** KiCad gives a via that touches no line or pad of its own net the net of the old pour round it when it next loads the file.
So `apply_pours.py` empties every pour and lays lines, vias and pours before it saves once.
