rp18 (pod agent 24, 2026-12-18): rp17 with the generator corrections of 2026-12-09 (docs/HANDOFF_ROUTING.md 19.c),
frozen for the layout.  Generated whole by the README's six steps (gen/fpga.py, gen/lpf.py, gen/library.py,
gen/schematic.py, gen/project.py, tools/sch_check.py) with DRONECHIRP_DATE=2026-12-18, so every title block carries
the freeze's date; never hand-edited.  The router builds from this directory (gen/board.py's DRONECHIRP_HW_FROZEN, the
route scripts' HW): hardware/ stays rp17 until a routed rp18 board is installed there.

What is here: the twelve sheets, the project (.kicad_pro, .kicad_dru, sym-lib-table, fp-lib-table), checks/ (erc.json,
netlist.net, roles.json as tools/sch_check.py writes them), netlist.net and lib/ (tools/netlist_freeze.py's copies, the
frame the earlier revisions use), rp18_vs_rp17.txt and netlist_same_full.txt (tools/netlist_freeze.py), and the check
outputs pin_audit.out, net_check.out and doc_check.out.  lib/DroneChirp.3dshapes leaves out the three vendors' models
(QTH, BWSMA, BWMMCX: docs/VENDOR_DATA.md), as hardware/lib does.

netlist.net md5 4eb4cbd7 (the date lines aside, identical to the rp18 the coordinator recorded on 2026-12-18 from the
scratch run, md5 0da37bf3: tools/netlist_same.py IDENTICAL).  1,411 parts, 1,118 nets, 4,611 pins on nets, 79
library parts.

What changed against rp17 (rp18_vs_rp17.txt; netlist_same_full.txt):
- No part added or removed; no pin of a kept part changed net.
- J101's value: REF IN at "+6 to +16 dBm" (was +4): the pad's +6 dBm floor (HANDOFF_ROUTING 19.c).  Its silk lines
  come from gen/ when the board is generated.
- The signal sheet's two notes: REF IN's (the flight's 125 MHz LBE-1421 first, the lab's 10 MHz second) and the loop
  filter's (sim/pll_loop.py at 5.0 GHz with the 125 MHz reference: 102 kHz, 60 deg, 151 fs rms).
- gateware/dronechirp_ecp5.lpf (gen/lpf.py, outside this directory): FREQUENCY PORT "ref_mon_p" 125 MHz (was 10).
  The gateware's own build does not read that file: LiteX writes its constraints from gateware/soc.py, whose
  add_period_constraint has given REF_MON 125 MHz since 2026-12-01.  The board's LPF feeds tools/net_check.py,
  tools/doc_check.py and gateware/tools/lpf_compare.py.
- Every sheet's title-block date: 2026-12-18.  The project, rules and library tables are rp17's.

Checks (each the same as rp17's): ERC 0 on 12 sheets; pin audit PASS (858 / 77 / 53 / 0 / 0 rows, 0 FAIL, 16 DNP
variants); net_check 1,411 parts, 1,118 nets, 273 of 273 paths, 0 problems; doc_check 67 claims in 6 documents, 333
matches, 0 stale.
