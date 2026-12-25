# The new rules of 2026-12-22 to 12-24 against this board

Every rule that ai-pcb-design gained between its commit 8712e84 and 2026-12-24 (guide and tools; 433 rows), read against DroneChirp-ECP5 as it
stands (netlist rp18, 103 nets open on `hardware/`). Made on 2026-12-24 by Claude Opus 5.6.

- **met**: true of the board today, with the evidence. **fixed**: was not true, and is since today. **NOT**: applies and is not met. **open**: applies and
  was not checked tonight, or can only be checked on the routed board. A blank means that the rule does not apply, with the reason.
- Counts: 161 do not apply; 151 met; 14 fixed today; 32 not met; 75 open.

## The rows that were not met

| rule | state | evidence | changed |
|---|---|---|---|
| design-for-bringup: Count the steps by kind. | NOT | there is no bring-up document for this board (docs/ has none; the pod has docs/BRINGUP.md): write it before the order |  |
| design-for-bringup: List what a power cycle takes away, and give the software one command that puts it back with the cables in. | NOT | the same document: what a power cycle takes away (delay setting, synthesizer, band switches) |  |
| design-for-bringup: Let a fresh reader walk the bring-up plan with a perfect board in mind, reading what each program really does, before the boards exist. | NOT | needs the bring-up document first |  |
| design-for-bringup: Build the pretend board from the circuit's own model, not from the program that will talk to it. | NOT | the host simulator (firmware/test/sim.c, gateware/firmware/sim) is written by hand, not from the netlist |  |
| fast-digital: Sweep the drive strength of every unterminated bus before ordering, with the routed copper. | NOT | the SDRAM's lines have no series resistors and the board is not routed: sweep the drive on the finished copper. The gateware uses SLEWRATE=SLOW on all but the clock (gateware/dc_platform.py) |  |
| firmware-and-gateware: Before the board exists, run the Verilog that the bitstream is made from, all of it, with the PC's real program at its serial pins. | NOT | each core is simulated and the CPU's firmware runs against a hand-written stand-in; the whole SoC with the PC's program has never been run |  |
| firmware-and-gateware: Break every joint and hold every line of the board's own netlist, one at a time, in the simulator that the bring-up program runs against. | NOT | no simulator is wired from the netlist, so no joint can be broken in it. The largest gap of the board beside its routing |  |
| firmware-and-gateware: Let someone who has not seen the controller write the chips' models, and make every silence of a data sheet a parameter. | NOT | the chip models in firmware/test were written with the firmware |  |
| firmware-and-gateware: Cut every wire of the netlist, one at a time, and ask whether anything notices. | NOT | needs a simulator wired from the netlist |  |
| fpga-tools: Name the ECP5 multiplier yourself to get its input registers. | NOT | the down-converter's and the monitor's multipliers still use fabric registers; both meet timing, so it is margin and not a fault |  |
| fpga-tools: Demand that every placement seed meets the clock, not one. | NOT | the build of 2026-12-01 tried one seed. Tonight's rebuild runs two | see gateware/README.md |
| fab-package-and-order: Count holes per square metre before the order: | NOT | 3,695 vias and 282 pad holes on 0.0189 m2: 211,000 holes per square metre, over JLCPCB's 150,000: an extra charge | the order notes and the cost estimate now say it (shared files from the pod) |
| mechanical: No track of another net under a connector's metal shell, on the side it sits on. | NOT | on the USB-C's side, inside its courtyard, run USB_CC1, USB_CC2 and the pair (hardware/, 14 pieces): most are its own pins' ways out; to be kept clear of the shell on the new routing |  |
| power: A USB device with its own supply must know whether the host's port is on. | NOT | U1202 runs from the board's 3.3 V with no word of the port: with the PC off it pulls D+ up. FTDI asks for VBUS at RESET# or PWRSAV# (pin 59, unconnected) | no change without a new netlist. For the next one: R1204 (10 k) to VBUS with 15 k to ground |
| planned-copper: A grounded pin too narrow for a via gets a stub and a via of its own in the plan: the fill is no connection once other nets' pours surround the chip | NOT | the plan leaves 30 ground pins without a way (RAIL PLAN GND LEFT in the router's log): the new run gives each fine pin a via first | tonight's run s1 |
| planned-copper: A new supply line on a plane's layer cuts the plane. | NOT | 1 mm supply lines cross In2 and In5 under the PHY and the pMCU and close those pins: see docs/HANDOFF_WHY_NOT_ROUTED.md | tonight's runs s1 and s2 lay them last |
| silkscreen: Where a generator drops a footprint's mark for lack of room, it tries a dot for every part left with none, not only for those it dropped one from. | NOT | 145 of 150 parts have a dot or triangle at pin 1 on the finished silk; U1415, U1505 and X1001 have none (Y1101 and Y1201 are crystals that may be turned) | to be drawn with the next layout |
| circuit-and-system: Build the model from the finished netlist, or compare the two before quoting a result. | NOT | the simulations take values from the generators' tables (gen/levels.py), not from the netlist |  |
| circuit-and-system: Generate the bench from KiCad's netlist: | NOT | no bench is made from KiCad's netlist: the largest open point beside the routing |  |
| circuit-and-system: Give every rail its regulator's own rise and its own voltage. | NOT | they belong to such a bench |  |
| circuit-and-system: Firmware polls a rail's monitor up to a time limit; it does not wait a fixed time. | NOT | they belong to such a bench |  |
| circuit-and-system: Run the corners of the converters' and memories' timing as whole-board runs, | NOT | they belong to such a bench |  |
| circuit-and-system: A PLL's feedback goes through a real clock buffer in the model, | NOT | they belong to such a bench |  |
| circuit-and-system: Block RAM that the configuration loads starts at zero on the chip and undefined in a simulator. | NOT | they belong to such a bench |  |
| circuit-and-system: A model that watches for overspeed complains after several short periods, not one edge. | NOT | they belong to such a bench |  |
| circuit-and-system: Strip the bench's progress marks before searching the console: | NOT | they belong to such a bench |  |
| circuit-and-system: A shortened wait shortens everything. | NOT | they belong to such a bench |  |
| circuit-and-system: Slowing one clock in the bench to save time breaks the models that watch it. | NOT | they belong to such a bench |  |
| circuit-and-system: A bench that stops or speeds up a block during start-up hides how that block recovers. | NOT | as above |  |
| circuit-and-system: Drive the net, not a name for it. | NOT | as above |  |
| circuit-and-system: Take every power stage through every loss of supply: | NOT | as above |  |
| with-the-owner: Before a first order, say what rev A is worth if it misses: Jason sets the quantity from that. | NOT | what rev A is worth if it misses was never written for this board: a question for the owner |  |
| design-for-bringup: Before the step that joins two boards of one kind, ask what must differ between them | fixed | two boards of one order woke with the same two Ethernet addresses (gateware/firmware/config.c) | the defaults take 24 bits from the flash's own number; two new host tests. The fixed fallback IP address is still the same on both: set it on the second board where no DHCP answers |
| fast-digital: On an ECP5 the clamps to the bank's supply are always there on the left and right banks, and off by default on the top and bottom ones and bank 8. | fixed | the SDRAM reads through banks 0 and 1, the flash through bank 8: both had no clamp | CLAMP=ON in gateware/dc_platform.py and gen/lpf.py; build.py refuses a build without it, proved with two planted faults; a small design shows it in the bitstream's text |
| fast-digital: A strap resistor's limit is in the configuration guide, not in the pin's logic levels. | fixed | CFG0 and CFG2 went to ground through 1 k (R1002, R1003); Lattice wants less than 500 ohm | the order takes 330 ohm (gen/parts.BOM_SWAP_REF); tools/route_straps.py checks each strap, proved with three planted faults |
| firmware-and-gateware: Run the compiled program, not only its logic, against the netlist before ordering. | fixed | the pMCU's program had never been held against the netlist | firmware/test/test_netlist.py: 41 pins, 29 addresses, 23 resistors agree; 119 planted faults, all noticed. The compiled program itself is still not emulated |
| firmware-and-gateware: Take the emulated board's truth from the copper, the netlist and the data sheets, never from the firmware's headers. | fixed | the simulator takes its addresses from the firmware's headers | the same test holds those headers against the netlist |
| firmware-and-gateware: A sensor can answer and have stopped measuring. | fixed | a TMP117 that answers but no longer converts held its heater on for ever | firmware/src/tmp117.c watches Data_Ready and the limit registers (from the pod); 23 test failures before, none after |
| fpga-tools: Make the build fail on nextpnr's hold warnings: it calls a clock "met" while its hold times are broken. | fixed | nothing stopped a build with a broken hold time | build.py holds_of(); planted fault refused |
| fpga-tools: An ECP5 design can build clean, meet timing, load, and still be dead: count the global clocks. | fixed | the bitstream of 2026-12-01 has ten global clocks and the limit had been raised from 8 to 16 | the limit is 8 again; the three recovered-clock meters are left out by default; nine clocks planted: refused |
| fab-package-and-order: A part marked do-not-fit still has paste in KiCad 10's gerbers. | fixed | 16 do-not-fit parts carried paste | mfg/make_release.py plots the paste without them and tools/paste_check.py is a release gate (shared files from the pod) |
| fab-package-and-order: Rehearse the release while the board is still being routed. | fixed | the release had never been tried: the notes said 'comes with the routed board' | mfg/release_rehearsal.py. It found the RJ45 jack's LED pins 0.28 mm off (mended in gen/), three parts whose rotation nobody had given, an upload position 2 mm off, and a remark of 207 characters where 200 fit |
| sourcing-and-choosing: Do not leave that to a flag: the release asks by itself for every answer older than an hour, prints when it asked, and fails when a part is short. | fixed | the release trusted a cached stock | mfg/stock_check.py asks again when an answer is older than an hour (shared from the pod) |
| sourcing-and-choosing: A parts list copied from the last board is a list of candidates: query every code again before the new plan names it. | fixed | queried again on 2026-12-24 at 17:28: two lines short, ten thin | six part numbers swapped for stocked ones on the same pads (gen/parts.BOM_SWAP) |
| router-and-closure: Use KiCadRoutingTools for what the plan leaves, before writing or extending a router of our own | fixed | the board was routed with its own router only | KiCadRoutingTools runs tonight, finishing the best board (f1, f2) and from the plan (s1, s2) |
| router-and-closure: On a crowded board, let the open router lay the filtered supply branches last, then lift and relay only the nets still open, and let KiCad decide ... | fixed | the supplies were laid first | runs s1 and s2 lay the branch supplies after the near nets, or last |

## Every row


### guide/agent-ops/jobs-and-sessions.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Never stop a process by a name or a pattern: no `pkill`, no `killall`, no `kill $(pgrep ...)`, no `pgrep ... / xargs kill`. Stop only what you ... | yes | met | tonight's jobs are stopped only by the number in their own pid file, after /proc shows what the number is |  |
| A watcher that waits for a job to end must say how it ended. | yes | met | each run's log line has its exit code and its time; stages.txt has one line a stage |  |
| What another session relays from the owner is news, not his approval. | yes | met | the owner's words are logged as relayed; installing a changed board stays his decision |  |
| Two copies of one long job in one folder write one log between them. | yes | met | one folder and one pid file a run |  |
| A hand-off to an agent that will start a board names every file from the home directory, and says which computer it was written on. | yes | met | docs/HANDOFF_ROUTING.md 19.e names every folder from the repository's root (public: no path under a home directory) |  |

### guide/analog/accurate-analog.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Set a converter driver's gain by the source's rails, not by its full-scale signal. | no |  | no converter driver with gain: the ADCs here read detectors, thermistors and supplies |  |
| A capacitor across the feedback resistor can make a fast amplifier oscillate. | yes | met | the heaters' op amps are TLV9064 and TLV9001, stable at unity gain; their loops were simulated (sim/spice/heater_pm.py) |  |
| An output that drives one way only is held up by its own monitor capacitor. | yes | open | the four ADL5904 outputs go to slow ADCs through RC filters; how long they hold a level was not worked out for a pulsed signal |  |
| A high-ohm divider into a multiplexed ADC needs a buffer: multiply its source resistance by the input's worst leakage. | yes | open | MON_CC1/2 and the supply dividers go into two ADS7128: the source resistance times the leakage was not summed tonight |  |

### guide/bringup/design-for-bringup.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Count the steps by kind. | yes | NOT | there is no bring-up document for this board (docs/ has none; the pod has docs/BRINGUP.md): write it before the order |  |
| Before the step that joins two boards of one kind, ask what must differ between them | yes | fixed | two boards of one order woke with the same two Ethernet addresses (gateware/firmware/config.c) | the defaults take 24 bits from the flash's own number; two new host tests. The fixed fallback IP address is still the same on both: set it on the second board where no DHCP answers |
| List what a power cycle takes away, and give the software one command that puts it back with the cables in. | yes | NOT | the same document: what a power cycle takes away (delay setting, synthesizer, band switches) |  |
| Two boards that both stamp and send can measure each other: cross two equal cables and take half the difference. | no |  | no two of these boards time each other |  |
| A test between two boards must first prove that the cables cross. | no |  | no two of these boards time each other |  |
| Let a fresh reader walk the bring-up plan with a perfect board in mind, reading what each program really does, before the boards exist. | yes | NOT | needs the bring-up document first |  |
| Give every jack its limits as data, beside the table of tests. | yes | met | docs/HARNESS.md has direction, coupling, level and DC for every jack; it is a table for people, not data a program reads |  |
| Put the bench's own test signal through the filters on paper first. | no |  | no radar receiver on this board |  |
| Build the pretend board from the circuit's own model, not from the program that will talk to it. | yes | NOT | the host simulator (firmware/test/sim.c, gateware/firmware/sim) is written by hand, not from the netlist |  |

### guide/build-system/generators-and-build.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Every generator is a step of the one build command: `grep` the build script for each script in `gen/`. | yes | met | build.py runs the generators in one order and stops at the first failure (README, Building); gen/board.py is run by the routing scripts |  |
| A stage refuses an input whose own check failed. | yes | met | build.py stops at the first failure; the release stops at each gate (mfg/make_release.py GATES) |  |
| After a change in a generator, compare the output with the last commit, form by form, without the identities. | yes | met | tools/netlist_same.py and tools/rebuild_dump.py compare a rebuild with the last one |  |
| A file the generators read is made by the build, not by a tool somebody ran once. | yes | met | the footprints' sizes are made by gen/library.py (build/courtyards.json is written by it) |  |
| A clean-up that runs only under a one-off flag must run at every build. | yes | met | planned copper is laid new at each run; no kept routes |  |
| Make every shared step say which board it tested. | yes | met | the shared tools take the board's name from gen/board_info.py and print it |  |

### guide/fast-digital/fast-digital.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Slow shift-register lines need the resistor too: | yes | open | SPI_SCK and SPI_MOSI go from the pMCU to two attenuators, the synthesizer and the band latches; the edge at each load was not simulated |  |
| Sweep the drive strength of every unterminated bus before ordering, with the routed copper. | yes | NOT | the SDRAM's lines have no series resistors and the board is not routed: sweep the drive on the finished copper. The gateware uses SLEWRATE=SLOW on all but the clock (gateware/dc_platform.py) |  |
| The attributes of an FPGA's hard blocks are part of the schematic: list each against the circuit at its pins | yes | met | both reference clocks come through 100 nF (C135, C136, C139, C140) and gateware/soc.py lines 195 and 270 set REFCK_DCBIAS_EN and REFCK_RTERM |  |
| On an ECP5 the clamps to the bank's supply are always there on the left and right banks, and off by default on the top and bottom ones and bank 8. | yes | fixed | the SDRAM reads through banks 0 and 1, the flash through bank 8: both had no clamp | CLAMP=ON in gateware/dc_platform.py and gen/lpf.py; build.py refuses a build without it, proved with two planted faults; a small design shows it in the bitstream's text |
| A line simulation that marks lines without failing the build is read once. | no |  | there is no line simulation in the build yet (see the drive sweep above) |  |
| A logic chain between an unconfigured FPGA and a jack needs its own off state. | yes | met | TRIG_OUT is held down by R1436, TX_EN by R401, both 10 k: nothing leaves a jack from an unconfigured FPGA |  |
| A strap resistor's limit is in the configuration guide, not in the pin's logic levels. | yes | fixed | CFG0 and CFG2 went to ground through 1 k (R1002, R1003); Lattice wants less than 500 ohm | the order takes 330 ohm (gen/parts.BOM_SWAP_REF); tools/route_straps.py checks each strap, proved with three planted faults |

### guide/firmware/firmware-and-gateware.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| A program that somebody else wrote, for another board or another chip, is run at this board's pins before the order: "unchanged, and its pins agree" ... | no |  | no program written for another board is flashed here |  |
| A check that the data sheet leaves in doubt must not stop the rest of a self-test. | yes | met | the firmware's checks go on after a failed one and report each (firmware/src/monitor.c) |  |
| A reset must clear every valid bit of a pipeline, and a test must try it at every clock. | yes | open | the cores have reset tests at chosen moments (gateware/sim), not at every clock |  |
| A reset does not recall what was commanded just before it. | no |  | no sweep controller: the FPGA plays patterns and does not talk to the synthesizer |  |
| Logic clocked by the board it controls needs a second clock that watches the first. | yes | met | the fabric's dp clock comes from the reference; the watchdog (U1004, MAX6369) and the 25 MHz oscillator watch from outside it |  |
| Before the board exists, run the Verilog that the bitstream is made from, all of it, with the PC's real program at its serial pins. | yes | NOT | each core is simulated and the CPU's firmware runs against a hand-written stand-in; the whole SoC with the PC's program has never been run |  |
| Break every joint and hold every line of the board's own netlist, one at a time, in the simulator that the bring-up program runs against. | yes | NOT | no simulator is wired from the netlist, so no joint can be broken in it. The largest gap of the board beside its routing |  |
| Test a bus slave against a master that keeps the standard to the letter; a home-made master and a home-made slave can be wrong together. | yes | open | LiteX's own buses are used; the cores' register banks are tested through csr by gateware/sim |  |
| A long check runs on a copy of what it checks that stays as it is, and an error that is not the design's stops it. | yes | met | the runs of tonight read frozen copies under build/ |  |
| A simulated board whose time is the PC's fails tests of a moment on a busy PC: let a test put its fault at the moment a command arrives. | yes | met | firmware/test/sim.c counts its own time, not the PC's |  |
| Let someone who has not seen the controller write the chips' models, and make every silence of a data sheet a parameter. | yes | NOT | the chip models in firmware/test were written with the firmware |  |
| Put the reset first in a clocked block that a behavioural model listens to. | yes | met | Migen writes the reset last in its own form; the two hand-written benches (tb_datapath.v, tb_patplayer.v) listen to no register |  |
| A path into another module's signals simulates and synthesizes to nothing. | yes | met | the build's log has 7 'used but has no driver' lines, all inside VexRiscv (tonight's build) |  |
| A task with arguments that several `always` blocks call on the same edge must be `task automatic`. | no |  | the two Verilog benches have no task called from several blocks |  |
| Test a chain of shift registers with a pattern and its inverse, not with the present setting. | no |  | no chain of shift registers |  |
| Run a unit's PC driver against the firmware's simulator from its first second. | yes | met | the PC's driver runs against the simulator in gateware's test_host (51 tests) |  |
| Give a detector a second event on the heels of the first. | no |  | no pulse detector in the gateware |  |
| Two converters, each with its own clock into the FPGA, need their words lined up, not only their bits. | yes | met | each lane has its own gearbox and its alignment is found from the pattern (cores/lagchk.py; run_datapath: offset 40 bits found) |  |
| Run the compiled program, not only its logic, against the netlist before ordering. | yes | fixed | the pMCU's program had never been held against the netlist | firmware/test/test_netlist.py: 41 pins, 29 addresses, 23 resistors agree; 119 planted faults, all noticed. The compiled program itself is still not emulated |
| Take the emulated board's truth from the copper, the netlist and the data sheets, never from the firmware's headers. | yes | fixed | the simulator takes its addresses from the firmware's headers | the same test holds those headers against the netlist |
| Do not sample a switched current at a round interval. | yes | open | the heaters are linear pass devices, so no PWM ripple; the bucks' ripple at the supply monitors was not looked at |  |
| Choose constants on a hundred random starts or more, and test the winner on starts it was not chosen on. | no |  | no constant is chosen by trials on random starts, and no sensor of that kind |  |
| A sensor that measures freely will one day be read while it writes its results. | no |  | no constant is chosen by trials on random starts, and no sensor of that kind |  |
| Cut every wire of the netlist, one at a time, and ask whether anything notices. | yes | NOT | needs a simulator wired from the netlist |  |
| Try an asynchronous event at many moments, and count how many of them catch a planted fault. | yes | met | the clock crossings are measured in the place and route report, at most 4 ns (build.py CROSSING_LIMIT_NS) |  |
| Give the simulated board every load the real one will meet before trusting a fault detector. | yes | open | the heater fault detection was not tried against every load |  |
| A simulated plant made of pure sines hides whatever lives in the edges. | no |  | no resonant coil, touch pad or skin circuit |  |
| Whatever the firmware learns at start, learn twice and compare. | no |  | no calendar kept beside a time code |  |
| Two people holding hands move both pads; one person who touches something earthed moves one. | no |  | as above: no touch sensing |  |
| Read a touch pad beside a transmitting coil at several points of the coil's wave, and average. | no |  | as above: no touch sensing |  |
| Never learn a lower reading as the bare pad at once. | no |  | as above: no touch sensing |  |
| A block that keeps something beside the system's time follows the time's number, not a count of its pulses, and stops with a flag when the number ... | yes | met | the PPS counter follows the time stamp core's own number (cores/timing.py) |  |
| Test a LiteX part through a real register bank, by the registers' names, not by writing its signals. | yes | met | gateware/sim tests the cores through their register banks |  |
| Generate the design at its real size in the same sitting as the scaled-down test. | yes | met | the whole design is generated at full size for each build |  |
| "It runs" is no proof that the last command was taken. | yes | open | the synthesizer's lock is read back (test_lmx2572); whether every 'running' bit belongs to the last command was not gone through |  |
| "Nothing there" needs the counter that would have moved. | yes | met | the clock meters give the count itself; a missing meter is said to be missing |  |
| Sweep an asynchronous command over every cycle around the event that it may meet. | yes | open | run_startctl tries starts at 19 moments, not every cycle |  |
| A strobe "at the moment of" something has a delay: simulate it, and write the number beside the test point. | yes | open | the capture strobe's delay is not written beside a test point |  |
| A test partner must speak the protocol's start-up, not only its idle. | no |  | no link start-up: the transceivers send raw patterns, the network port is a chip |  |
| "Valid" is no proof that the pulse comes: count the pulses, and compare nothing while the count stands still. | yes | met | REF_MON and the PPS are counted (cores/clkmon.py) |  |
| A pin that must go to its safe level needs a way there that uses no clock that can stop. | yes | met | TX_EN goes low by its 10 k and by the pMCU, with no FPGA clock |  |
| Loading the FPGA is not a power cycle: its registers go back and the chips around it keep theirs. | yes | met | after a reload the firmware writes the expander's outputs and directions new (gateware/firmware/delay.c, undriven() and the enable), and the pMCU is asked for its state over I2C |  |
| A driver empties the unit's error queue before it sends, not only after. | no |  | rules for a bench instrument's PC driver with an error queue and user files; this unit has none |  |
| Press Ctrl-C at a thousand moments of a driver's query, and look at the hardware after the `finally` block. | no |  | rules for a bench instrument's PC driver with an error queue and user files; this unit has none |  |
| A driver kept in another repository goes stale the day the command reference changes, and its tests do not show it. | no |  | rules for a bench instrument's PC driver with an error queue and user files; this unit has none |  |
| Where the firmware keeps its own files in the store the user writes to, the user's commands refuse those names, and a test tries them. | no |  | rules for a bench instrument's PC driver with an error queue and user files; this unit has none |  |
| Write an expander's output values before making its pins outputs, and look up what the value register wakes as. | yes | met | delay.c writes the output registers before the configuration, because they wake as 0xFF; its tests hold it |  |
| "Off" must not hang on the bus that may have failed. | yes | met | HEAT_ARM and TX_EN are pins, not expander bits: off needs no bus |  |
| A limit kept in a chip's register has to be looked at again. | yes | met | the INA3221's and INA226's configuration is read back in every round (firmware/src/monitor.c, cfg_ok); the limits are kept in the program; since tonight the TMP117's limits are looked at every 3 s |  |
| A read from a chip that the stop switches off can be torn: look at the stop again before believing what was read. | no |  | no button that stops, no commanded supply |  |
| After a restart with outputs on, switch off what cannot be read back whole; never fill the gap with a default. | no |  | no button that stops, no commanded supply |  |
| Before writing an expander, read back that it is as you left it. | no |  | no button that stops, no commanded supply |  |
| A command that waits has to ask, before it switches on, whether everything was stopped meanwhile. | no |  | no button that stops, no commanded supply |  |
| A power budget counts the higher of where a supply is and where it is told to go. | no |  | no button that stops, no commanded supply |  |
| A sensor that is broken counts as over its limit. | yes | met | the heaters' sensors are TMP117 on a bus: a missing answer stops the heater (firmware/src/heater.c; test_heater) |  |
| A touch pad that never rises is shorted, not touched. | no |  | no touch pad |  |
| A timed output ends by the clock of the core that makes it. | yes | met | the pMCU times its outputs itself |  |
| A sensor can answer and have stopped measuring. | yes | fixed | a TMP117 that answers but no longer converts held its heater on for ever | firmware/src/tmp117.c watches Data_Ready and the limit registers (from the pod); 23 test failures before, none after |
| State a limit on light in each LED's own range. | no |  | no light effects |  |
| Blame no part while a shared stop or reset line is low, or was a moment ago. | yes | open | several sensors share one bus; no chip is blamed within the first second after a reset: not checked |  |
| Make a stop latch, and let it be cleared only with the number of the stop that was seen. | no |  | no stop button |  |
| An over-temperature limit has to let the permitted load through. | yes | met | the limit is 85 C and the zone is held at 25 to 65 C (docs/THERMAL.md) |  |
| Check the CRC and the status word that a converter sends anyway. | no |  | no converter with a CRC on this board |  |
| An FT2232H's ACBUS0 and BCBUS0 are TXDEN while that channel is a serial port | yes | met | U1202's ACBUS0 is not connected and BCBUS0 drives nothing that must rest |  |

### guide/firmware/fpga-tools.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Before planning a build on a large AMD part, check that a licence is issued for the computer that will run it. | no |  | AMD parts and Vivado; this board has an ECP5 and the open tools |  |
| The 7-series transceiver wizard gives each lane its own word-clock buffer even when all lanes share one reference. | no |  | AMD parts and Vivado; this board has an ECP5 and the open tools |  |
| In Vivado's simulator, do not index single bits out of a very wide vector inside a loop. | no |  | AMD parts and Vivado; this board has an ECP5 and the open tools |  |
| FPGA tool facts that cost hours | no |  | Vivado facts |  |
| The bench PC's `PATH` hides the system's tools behind a vendor's | yes | met | gateware/env.sh names the tools it uses |  |
| Vivado drops the tristates inside an IP Integrator module reference | no |  | Vivado's IP Integrator |  |
| FPGA tool facts | yes | met | the PLL's dividers come from LiteX's ECP5PLL and the report's clock list agrees with them |  |
| Read a generated constraint file against each pin's job. | yes | met | USB D+/D- are not on the FPGA; every input's pull is in gen/lpf.py by its name |  |
| Generate FPGA constraints for differential inputs from the pin plan. | yes | met | REF_MON and P2C_CLK are LVDS on the P ball; the N ball is no port (gen/lpf.py attrs) |  |
| Name the ECP5 multiplier yourself to get its input registers. | yes | NOT | the down-converter's and the monitor's multipliers still use fabric registers; both meet timing, so it is margin and not a fault |  |
| A Verilog concatenation is unsigned, and makes the whole expression so. | yes | met | the cores are written in Migen with signed signals; run_ddc has a negative frequency |  |
| Simulate a converter's DDR bus from its timing figure, not from "even bits on one edge". | no |  | no converter with a DDR bus |  |
| Demand that every placement seed meets the clock, not one. | yes | NOT | the build of 2026-12-01 tried one seed. Tonight's rebuild runs two | see gateware/README.md |
| Give the placement and routing step a time limit, and let its message say "try another seed". | yes | met | build.py SEED_TIMEOUT_MIN stops a seed and says so |  |
| Place and route a new block alone, on the real part, before it goes into the big build. | yes | met | gateware/tools/core_sizes.py builds each core alone |  |
| Prove the FPGA's pin plan with every primitive the board will ever ask of it, before the layout is routed. | yes | met | the 45F build places every port of the plan on its ball; gateware/tools/dcu_smoke.py did it for both transceivers |  |
| A transceiver's P and N may be exchanged on the board where that saves a crossing, if the exchange is written once and read by all. | yes | met | the exchanged pairs are listed once and read by gateware and checks (run_polarity 11 of 11, tools/pin_audit.py) |  |
| Make the build fail on nextpnr's hold warnings: it calls a clock "met" while its hold times are broken. | yes | fixed | nothing stopped a build with a broken hold time | build.py holds_of(); planted fault refused |
| Compare the configuration clock with the flash's limit for the command the FPGA uses, not with its headline speed. | yes | met | the flash is read with 03h (50 MHz at most) and MCCLK_FREQ is left at 2.4 MHz |  |
| Gateware written for a bring-up should need the least of its host. | no |  | no add-on board's bring-up gateware |  |
| An ECP5 design can build clean, meet timing, load, and still be dead: count the global clocks. | yes | fixed | the bitstream of 2026-12-01 has ten global clocks and the limit had been raised from 8 to 16 | the limit is 8 again; the three recovered-clock meters are left out by default; nine clocks planted: refused |
| A divided clock starts in as many places as it divides by: read which, and give the PC a way to start it again. | yes | open | the 1:4 gearbox's divided clock: the lanes are aligned by the pattern, so a different start is seen and corrected; the PPS to pattern delay over restarts was not simulated |  |
| An oscillator that follows another needs a range for both parts' errors, added. | no |  | no oscillator is steered from the FPGA |  |
| "No 8b/10b errors" does not prove a pair's polarity. | yes | met | the pattern's polarity is checked and told apart (run_polarity: exchanged pairs are named) |  |
| Plant the skew, the noise and the bad start in a bench, and check that the bench's own timing is random. | yes | open | the benches' random starts were not checked for being random |  |

### guide/firmware/rp2350.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| An RP2350's pads have their inputs off after a reset; an RP2040's have them on. A program written for the RP2040 reads 0 at every pin it never set up. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| RP2350 and the Pico SDK (2.1.1), two traps found on the bench: | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| Raspberry Pi's debugprobe builds for an RP2350 of your own without a patch | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| The SDK's USB reset interface lets the PC name a GPIO as the "activity LED", and the boot ROM drives it. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| The boot ROM runs none of your safety code. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| A failed write to something live needs an answer of its own. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| The Pico SDK's UART console blocks the loop, and its USB names are cut at 20 characters. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| Emulating an RP2350 through a watchdog reset into BOOTSEL: | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| Several RP2350s on one BOOT line need a diode each, and RUN a pull-up of its own. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| The Pico SDK does not wait for the STOP after an I2C address that nobody answers. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| To free an I2C bus after a restart, clock only while SDA is held low, then send START and STOP. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| After a multiplexer has switched, throw away what the ADC's queue already holds. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| Give an SPI converter's wires the controller's weakest drive that still meets its timing. | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| Test every way in that the documents name, on the board as it runs | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |
| Open-drain on an RP2350 | no |  | no RP2040 or RP2350: the board has an STM32G071, an FT2232H and the FPGA |  |

### guide/kicad/kicad.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Two KiCad AppImages started together in one `TMPDIR` mount over each other, and one waits forever. | yes | met | tools/kienv.py uses the unpacked copy |  |
| KiCad renames copper that touches another net's, and then its DRC finds no short. | yes | met | tools/route_kicad_pieces.py and net_check compare nets with the netlist, not with the board's own words |  |
| DRC slows with the square of the pieces on Edge.Cuts. | yes | met | 20 pieces on Edge.Cuts |  |
| DRC cannot see copper that shorts a net-tie coil to itself. | no |  | no net-tie coil |  |
| Run KiCad's own rule check on the parts alone, before any track. | yes | met | tools/route_courtyards.py and the DRC of the planned board alone ran before the router (docs/HANDOFF_ROUTING.md) |  |
| Schematic parity reports every unconnected pin of a part drawn in units. | yes | met | 0 parity differences on hardware/ (2026-12-22) |  |
| "Copper sliver" has no position in the JSON, and two pours of one net that touch make one at each end of the seam. | yes | met | the DRC's list is judged by kind and place; no sliver is reported |  |
| The pour runs straight over copper drawn inside a net-tie footprint, and the DRC says nothing. | yes | open | eight printed stubs (TL201 to TL304) are footprints with fp_poly copper: that the pour keeps away from them was solved in 2026-11, not looked at on the last fill |  |

### guide/manufacturing/cpl-rotations-and-preview.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| "Two pads and a tab" is not an unpolarized part. | yes | met | mfg/preview_check.py lists each part whose turn nothing predicts and the release stops on it |  |
| Lay JLCPCB's drawing of every chip down by the numbers of the upload file and compare pin for pin; a correction kept per package is not enough. | yes | met | the same check lays JLCPCB's drawing down by the upload file's numbers, pin by pin |  |

### guide/manufacturing/fab-package-and-order.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Product Description | yes | met | no two mask openings of different nets are nearer than 0.10 mm (board file, tonight) |  |
| Count holes per square metre before the order: | yes | NOT | 3,695 vias and 282 pad holes on 0.0189 m2: 211,000 holes per square metre, over JLCPCB's 150,000: an extra charge | the order notes and the cost estimate now say it (shared files from the pod) |
| A part marked do-not-fit still has paste in KiCad 10's gerbers. | yes | fixed | 16 do-not-fit parts carried paste | mfg/make_release.py plots the paste without them and tools/paste_check.py is a release gate (shared files from the pod) |
| No paste on the lands of a part that goes on by hand after the oven. | yes | open | which jacks JLCPCB fits and which are fitted by hand is not settled for this board; if a jack goes on by hand its lands must lose their paste |  |
| Where paste is printed onto holes in a pad, the order's remark names those holes by diameter and count. | yes | open | tonight's 0.15 mm holes in 220 pads lie under JLCPCB's range for filling (0.2 to 0.5 mm): name them in the remark, or make them 0.2 mm as the new routing does |  |
| Make the hand-solder list from the circuit, not from the position file. | yes | met | the by-hand list is written from the netlist (mfg/make_release.py write_parts) |  |
| Compare what stands off the board's edges with where the notes put the rails. | yes | open | six SMA jacks stand 4.57 mm past the short edges and the USB-C 0.48 mm past a side (board file): the panel request has to put the rails on the long edges |  |
| Every sentence of the notes that describes the board comes from the board file. | yes | met | mfg/fab_notes.py computes its sentences from the board |  |
| Make the whole order package while the board is on hold, under names that cannot be uploaded by mistake. | yes | met | a release with an open blocker is headed DRAFT; the scratch run of tonight writes under build/ |  |
| A small plug-in board with parts on both sides and gold contacts has to be ordered as a panel, and the panel decides whether it can be bevelled. | no |  | no gold contacts, no panel of designs, eight layers |  |
| Every different design on an assembled panel costs a whole set-up fee, and a word in the silkscreen makes a different design. | no |  | no gold contacts, no panel of designs, eight layers |  |
| On 4 layers a hole under 0.3 mm costs about $43 an order. | no |  | no gold contacts, no panel of designs, eight layers |  |
| Look up the moisture level before paying for baking. | yes | open | the moisture levels of the QFNs and BGAs were not collected; the notes leave baking to JLCPCB |  |
| A board wanted in February is ordered by mid-January: JLCPCB's Spring Festival break is three weeks of calendar, not four days. | yes | met | the board cannot be ordered before the February break is over in any case unless it routes this week |  |
| `FABRICATION_NOTES.txt` follows JLCPCB's order form line by line, and a release that does not is refused | yes | met | mfg/fab_notes.py writes the form's lines and tools/check_order_notes.py refuses others (shared files from the pod) |  |
| Re-read the order form each time Jason sends a screenshot, and change `FORM` in `tools/order_form/check_order_notes.py` first | yes | met | the same tool, form of 2026-12-24 |  |
| The gerber job file states a stack-up and a finish, and a generated board states KiCad's defaults. | yes | met | the stack-up and ENIG are in the board file, so the job file states them |  |
| Rehearse the release while the board is still being routed. | yes | fixed | the release had never been tried: the notes said 'comes with the routed board' | mfg/release_rehearsal.py. It found the RJ45 jack's LED pins 0.28 mm off (mended in gen/), three parts whose rotation nobody had given, an upload position 2 mm off, and a remark of 207 characters where 200 fit |

### guide/mechanical/mechanical.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| A square pin needs a hole for its diagonal. | yes | open | holes on the board: XT30 1.9 mm, USB-C 0.6 x 1.4 and 0.6 x 1.7, RJ45 0.9 and 1.63; the pins' own sizes were not read again |  |
| No track of another net under a connector's metal shell, on the side it sits on. | yes | NOT | on the USB-C's side, inside its courtyard, run USB_CC1, USB_CC2 and the pair (hardware/, 14 pieces): most are its own pins' ways out; to be kept clear of the shell on the new routing |  |
| A milled shell fits at the shop's default tolerance except for a few named sizes, and those are marked on the drawing. | no |  | no housing, printed part or cage in this repository's order |  |
| Test the path in by computer, with the parts on the board, not only the finished fit. | no |  | no housing, printed part or cage in this repository's order |  |
| A sliding part's stop is two flat faces, never the end of a slot. | no |  | no housing, printed part or cage in this repository's order |  |
| A sheet-metal cage has round inner corners. | no |  | no housing, printed part or cage in this repository's order |  |
| Print a shallow bowl standing on its edge. | no |  | no housing, printed part or cage in this repository's order |  |
| Weigh the mesh and give its numbers back to the simulation. | no |  | no housing, printed part or cage in this repository's order |  |
| Split a printed shell away from its widest circle, | no |  | no housing, printed part or cage in this repository's order |  |
| OpenSCAD 2021 takes minutes over 3D differences of finely curved bodies and seconds over flat ones. | no |  | no housing, printed part or cage in this repository's order |  |

### guide/parts/sourcing-and-choosing.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Do not leave that to a flag: the release asks by itself for every answer older than an hour, prints when it asked, and fails when a part is short. | yes | fixed | the release trusted a cached stock | mfg/stock_check.py asks again when an answer is older than an hour (shared from the pod) |
| A JLCPCB search row whose code has eleven characters and begins C99 is a catalogue placeholder, not an offer. | yes | met | no part number of the board begins with C99 |  |
| Two filters of one series can have different land patterns. | yes | met | each Mini-Circuits and RF360 filter has a footprint from its own drawing (gen/footprints_board.py) |  |
| A parts list copied from the last board is a list of candidates: query every code again before the new plan names it. | yes | fixed | queried again on 2026-12-24 at 17:28: two lines short, ten thin | six part numbers swapped for stocked ones on the same pads (gen/parts.BOM_SWAP) |
| An LED with one large and one small pad: prove which pad is the cathode, on a loose part with a meter, before the footprint is trusted. | yes | open | the board's five 0603 LEDs: polarity comes from the library and the preview check; no loose part was measured |  |
| Check that an LED is not taped face down. | yes | open | the board's five 0603 LEDs: polarity comes from the library and the preview check; no loose part was measured |  |
| "C0G" and "NP0" are one dielectric. | yes | met | the match strings accept both words |  |
| A regulator that starts only on an I2C command cannot power the thing that sends it. | no |  | no regulator waits for a bus command |  |
| Read which package and grade a noise table is for. | yes | met | the synthesizer's noise figures are for the fitted part (sim/pll_loop.py) |  |
| LCSC's PDF for an Analog Devices part may be a stub: take the maker's own. | yes | met | Analog Devices' sheets come through tools/adi_datasheet.py |  |
| To drive a 3.3 or 5 V output from a 3.3 V FPGA, use a two-supply translator, not a plain gate on 5 V. | no |  | no output above 3.3 V |  |
| A coil has to hold the converter's own current limit, not only the load's peak. | yes | met | the bucks' coils are chosen against the current limits (docs/THERMAL.md, docs/POWER_BUDGET.md) |  |
| Compare every limit a program may set with the worst of the part that backs it up. | no |  | no programmable limit backed by a fuse |  |

### guide/placement/placement.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Near is not joined. | yes | open | capacitors join their pins through planned copper; tools/route_l8tree.py checks distance and vias, not that the two share copper |  |
| For a block of 15 to 45 parts, annealing works well, if the rules name the few distances that matter. | yes | met | placement was made by rules with named distances (gen/place_digital.py) |  |

### guide/planning/before-the-schematic.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| A size is such a number. | no |  | planning before a schematic; this schematic is finished |  |
| A research agent's facts go into the repository as a document with its sources, the same hour, each marked with how far it was checked. | yes | met | docs/research has every report with its sources |  |
| A schematic published as a PDF with outlined text can still be read in full: render it, tile it, and have agents transcribe it under a ... | no |  | planning before a schematic; this schematic is finished |  |
| Cut a system into boards only where no fast signal crosses, and give each cut its reason in the plan. | no |  | planning before a schematic; this schematic is finished |  |
| "None found" after one search is a count, not a finding: search for the products that contain the block. | no |  | planning before a schematic; this schematic is finished |  |
| Ask how hard a date is before planning round it. | no |  | planning before a schematic; this schematic is finished |  |
| Rate each idea by the hours a person must spend at the bench to make it work, beside its cost and its odds. | no |  | planning before a schematic; this schematic is finished |  |
| When a design follows a published one, mark every number and part class that came from it, and ask of each what the requirement alone would have ... | no |  | planning before a schematic; this schematic is finished |  |
| Write the firmware against a simulated board before the schematic is drawn: it reviews the circuit. | no |  | planning before a schematic; this schematic is finished |  |
| Look for a data sheet in the sibling boards' folders before the web, and search their logs for the part. | yes | met | no sheet is missing for the new parts (docs/TO_FETCH.md) |  |
| Before the schematic, put the driver's output table beside the receiver's input table for every pair of parts, in a script. | yes | met | levels between chips are in docs/SIMULATION_PLAN.md and tools/pin_audit.py |  |
| A data sheet whose pages are pictures answers no text search: look at its pages before writing "not given". | no |  | planning before a schematic; this schematic is finished |  |
| List everything else on the airframe that transmits, against the payload's band. | yes | met | the airframe's 2.4 GHz link against the band is in the pod's hand-off |  |
| In a band shared with Wi-Fi, put a number on the other users before choosing where to fly. | no |  | planning before a schematic; this schematic is finished |  |
| A second band means reading its rules from the text again: the list of emissions changes with the band. | no |  | planning before a schematic; this schematic is finished |  |
| An instrument with a return date puts what only it can measure first, and that is usually the cheap passive hardware. | no |  | planning before a schematic; this schematic is finished |  |
| Before taking a part on a risk, put the risk in the system's own units and look for a sibling on the same pads. | no |  | planning before a schematic; this schematic is finished |  |
| A power amplifier's headline figures have a duty cycle: find the row for yours, and plan at that row. | no |  | planning before a schematic; this schematic is finished |  |

### guide/power/coils-and-magnets.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Spiral coils drawn in copper: their inductance, resistance and heat, and what their field can and cannot do to a magnet, to steel and to a conductor. | no |  | no coil in copper and no magnet |  |
| PCB coils: | no |  | no coil in copper and no magnet |  |
| All from Hertz to Heart (a 66 mm heart-shaped coil lighting battery-less 49 mm tokens), 2026-12-24; simulated in time with | no |  | no coil in copper and no magnet |  |
| the coils as drawn, not built. | no |  | no coil in copper and no magnet |  |
| Feed a series-resonant transmitter from a low rail, not through a resistor. | no |  | no coil in copper and no magnet |  |
| Few turns keep the tank's voltage off a child's fingers. | no |  | no coil in copper and no magnet |  |
| In the US, stay under 490 kHz. | no |  | no coil in copper and no magnet |  |
| Give the transmitter and the token the same capacitor, from the same reel | no |  | no coil in copper and no magnet |  |
| A clamp on a token is a heater on bare FR-4: check its surface, not its rating. | no |  | no coil in copper and no magnet |  |
| For a given outline and copper, the power a coil needs for a given field does not depend on its track pitch. | no |  | no coil in copper and no magnet |  |
| An air-core PCB coil moves a magnet easily and plain steel hardly at all. | no |  | no coil in copper and no magnet |  |
| Limit the average power of each pixel of a coil array, not only of the array. | no |  | no coil in copper and no magnet |  |
| An 8 x 8 array of four-layer spirals routes with no spare layer. | no |  | no coil in copper and no magnet |  |
| A spare disc magnet and a ruler are a calibrated field source. | no |  | no coil in copper and no magnet |  |
| Two crossed pairs of D-shaped spirals make a turning field on an ordinary four-layer board. | no |  | no coil in copper and no magnet |  |
| Time the field from a Hall sensor under the magnet; do not just turn it. | no |  | no coil in copper and no magnet |  |
| Put the Earth's field into the simulation of a loose magnet. | no |  | no coil in copper and no magnet |  |
| One three-axis Hall sensor cannot say which side a magnet is on. | no |  | no coil in copper and no magnet |  |
| Choose a small bridge's PWM frequency from its blanking and dead times. | no |  | no coil in copper and no magnet |  |
| Make up for a bridge's dead time at both ends of a pulse. | no |  | no coil in copper and no magnet |  |
| A chopper's current limit is not a heat limit; a small resettable fuse in the motor's own supply is. | no |  | no coil in copper and no magnet |  |
| A magnet free to roll must be simulated from every roll. | no |  | no coil in copper and no magnet |  |

### guide/power/converters.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Switching converters, bridges, shunts, and the regulators beside a receiver. Split from power.md on 2026-12-24. | no |  | a heading |  |
| Inductive loads | yes | met | no coil, motor or relay is switched |  |
| Switching converters: | yes | open | the bucks' hot loops are planned copper after the data sheets; sim/pi solves the rails, not the loops |  |
| Current sensing: | yes | open | shunts have sense pairs planned as Kelvin lines; to be judged on the routed board (tools/route_gates.sh) |  |
| Gate drive: | yes | met | only the bucks' internal gates; the two input FETs are driven by the LM74800 |  |
| Before drawing a converter, read the maker's evaluation board (circuit, parts list, layout) and its forum. | yes | open | the evaluation boards of LM76005 and LM61460 were not read again tonight |  |
| Read when a converter's "output discharge" works: often only while it is enabled. | no |  | no output discharge is relied on |  |
| Count the regulator's own shunt and the copper after its feedback point in the drop to a connector. | yes | met | the drop is computed with the shunts in it (sim/pi) |  |
| Add up every capacitor on a small regulator's output and compare the sum with its maximum. | yes | met | U901 (LP5907) has 1 uF and the blocks' small capacitors, under its 10 uF |  |
| If a bridge's supply never gives up on a short, make the short impossible in hardware: one drive pin, squared before it is split. | no |  | no bridge |  |
| Take the voltage of a resonant tank from ground, not across its capacitor. | no |  | no resonant tank |  |
| Leave the bootstrap capacitor out of the switching node's pour. | yes | open | the switch nodes' pours against the bootstrap capacitors: not looked at tonight |  |
| An INA3221 stands 26 V on its inputs, so a raw supply jack reaches it through a divider | yes | met | +VIN (up to 26 V) is watched by an INA226 (36 V); the INA3221s watch rails of 5 V and less |  |
| Gate every regulator fed from 5 V with the FPGA's own 3.3 V. | yes | met | the regulators of the FPGA's neighbours run from +3V3. Three run from +5V (U106, U404, U405): their loads reach the FPGA only through capacitors or the pMCU's 5 V tolerant pins |  |
| Where the signal's band is the switching converters' own band, lock them to the sampling clock and to the measurement's period. | no |  | no receiver band at the converters' frequency; the bucks' SYNC pins are strapped |  |
| A buck converter's suffix letter can decide whether it belongs near a receiver. | yes | met | SYNC of both LM76005 is held high through 100 k (R1308, R1346): fixed frequency |  |
| Ask of every switching part what it does at light load. | yes | open | TLV62569 (1.2 V core) skips pulses at light load; the core's load is over an ampere in use |  |
| A low-noise LDO has three figures to read before its headline one | yes | met | TPS7A9401 from 5 V and 3.3 V: 5.7 V at most, checked in the pin audit |  |

### guide/power/fuses-and-limits.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Electronic fuses, converters' own current limits and the monitors beside them: which of them acts first, and with what spread. | no |  | a heading |  |
| An electronic fuse with a slow start is a linear regulator while it starts: check switch-on into the heaviest resistive load against its plot of time ... | no |  | no electronic fuse; the TPS2121 muxes switch 5 V |  |
| A converter's programmable current limit has an error in millivolts, not in percent: at a small setting it is the whole setting. | no |  | no programmable limit |  |
| A limit in firmware beside a limit in a chip: compare the firmware's number with the chip's least, not its typical. | yes | met | the firmware's alarms lie under the bucks' limits (docs/POWER_BUDGET.md) |  |

### guide/power/power.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Check the short nets between two parts, not only the rails. | yes | open | the switch nodes are planned copper 1 mm and wider; that the router did not finish one with a thin track is judged by route_gates on a finished board |  |
| Solve the supply drops on the planned board, before the router. | yes | met | the supply plan was solved before the router (docs/HANDOFF_ROUTING.md 18, dc.py --landing) |  |
| An ESD array's supply pin on a rail lets a live board feed a dead one. | yes | met | U1201 (USBLC6) has its supply pin on VBUS, not on a rail of the board |  |
| A rail with a window at a connector is set above its nominal, and the step is simulated before the inductor is chosen. | no |  | no connector with a supply window |  |
| An output that is fed through a coil is a supply pin: check its voltage at the pin. | no |  | no output fed through a coil |  |
| A regulator with a large output capacitor needs a way out when its input is shorted. | yes | open | TPS7A9401 behind +5V with 10 uF: the input shorted was not simulated |  |
| An input switch that slows the inrush works its MOSFET in the linear region: check the switch-on current against the safe-operating-area diagram's DC ... | yes | open | the switch-on through Q1301/Q1302 into 57 uF against the AO4262E's safe area: not worked out tonight |  |
| An interlock on a depletion-mode stage must wait for the gate, not only for the negative rail. | no |  | no depletion-mode stage and no RP2350 |  |
| And at switch-off the gate's supplies must outlive the drain. | no |  | no depletion-mode stage and no RP2350 |  |
| To lower a running supply's limit, tell the converter first and the monitor's trip after the current has come down. | no |  | no depletion-mode stage and no RP2350 |  |
| On an RP2350A the four ADC pins (GPIO26 to 29) are not fault tolerant; the others are. | no |  | no depletion-mode stage and no RP2350 |  |
| Drop a supply for LEDs with a silicon diode, not a Schottky, when the drop is there to protect them. | no |  | no addressable LEDs |  |
| A second source on a buck's output can stop the buck from starting. | yes | met | USB joins behind the bucks through the TPS2121, which blocks reverse current |  |
| A USB device with its own supply must know whether the host's port is on. | yes | NOT | U1202 runs from the board's 3.3 V with no word of the port: with the PC off it pulls D+ up. FTDI asks for VBUS at RESET# or PWRSAV# (pin 59, unconnected) | no change without a new netlist. For the next one: R1204 (10 k) to VBUS with 15 k to ground |
| Work out what a P-FET on the USB path does at plug-in. | yes | met | VBUS goes through the TPS2121's slow start (MUX_SS); 5.7 uF stand at the port |  |
| A supply pin that draws milliamps should take the battery as it is; do not name it by a voltage the other board must make. | no |  | one input, straight from the battery |  |
| Trace every path from a switched rail back to its own enable. | yes | met | BUCK5_PG (U1303) enables U1313 through 56 k and 100 k; U1313's rail has no way back to it |  |
| Pull-ups that hang on a power-good load it: work out its level with every branch pulled low. | yes | met | VCCA_PG drives one enable through 10 k; BUCK5_PG drives one enable and one input of the FPGA |  |
| A TVS diode's stand-off voltage is not what it lets through. | yes | met | D1301 (SMBJ28CA) clamps at 45 V; the LM74800 bears 65 V and the AO4262E 60 V; behind them the overvoltage cut-off opens at 28.3 V and 47 uF hold the rail under the INA226's 40 V (computed) |  |

### guide/reviews/design-reviews.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Give the walk to a reader who has the netlist, the board, the interface and the data sheets, and none of the design's history, and ask two things ... | yes | met | docs/DESIGN_REVIEW_PROMPT.md; outside reviews of 2026-11 are in docs/HANDOFF_AUDIT.md |  |
| Give the author's review two fresh readers for the tables. | yes | open | reviews by a fresh reader: due again before the order, on the routed board |  |
| Have a second agent read the finished netlist against the data sheets before any copper is laid, and give it the sheets and not your conclusions. | yes | open | reviews by a fresh reader: due again before the order, on the routed board |  |
| Give a fresh agent the commit, the standard's text and leave to break the code: it finds what the author's tests cannot see. | yes | open | reviews by a fresh reader: due again before the order, on the routed board |  |
| Before the order, give one fresh reader the questions above the board: is this the right architecture, will it work with what it must join, could it ... | yes | open | reviews by a fresh reader: due again before the order, on the routed board |  |
| Before ordering a board that follows a published design, hold a review from first principles: one agent designs from the requirements alone, one ... | yes | open | reviews by a fresh reader: due again before the order, on the routed board |  |
| Give the order's files to a reviewer of their own, with the release folder and the data sheets and nothing of the design's history. | yes | open | the order's own review comes with a release that can be ordered |  |
| A review package says what it leaves out. | yes | open | as above |  |
| A reason why a limit may be passed is itself a sum: do it. | yes | met | the margins are in docs/POWER_BUDGET.md and sim/budget.py at their worst corner |  |
| A threshold row is checked at its worst corner, not at its typical value. | yes | met | the margins are in docs/POWER_BUDGET.md and sim/budget.py at their worst corner |  |
| Redo a reviewer's sum before using its number: the doubt can be right where the number is wrong. | yes | met | the margins are in docs/POWER_BUDGET.md and sim/budget.py at their worst corner |  |
| Give an outside reviewer a made copy, outside the repository, not a clone. | yes | open | for the next outside review |  |
| Tell an order's reviewer how its files are written where one has misread them, and check a claim about a Gerber in the Gerber. | yes | open | for the next outside review |  |

### guide/rf/lines-launches-and-layout.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Or buy a frame whose foot has notches, and let the lines through on the top. | yes | open | the shield frames sit on clips (24 S0911-46R); that no line runs under a frame's foot is to be looked at on the routed board |  |
| Choose a can by its first resonance, before the placement. | yes | open | the cover's first resonance was not computed for this board |  |
| Count a fence side by side: the ground on each side of a line needs vias of its own, and a via across the line is none. | yes | met | fence vias are planned on both sides of each line (gen/routes.py) |  |
| In a bus of switched RF lines, order the tracks by which two can be on at once, and count their vias too. | yes | met | what leaks between the pairs is solved in sim/pair_leakage.py |  |
| Ground vias between two parallel lines are worth 7 dB, not a total cure: | yes | met | as above |  |
| Leave a strip of the first inner ground across an end launch's void, right at the board's edge. | yes | met | tools/launch_check.py; the solve of the launch is in sim/rf_launch |  |
| The parts behind a jack need the relief too, the ESD diode's pad included, and In2 can be the floor. | yes | met | the lands behind the jacks are solved as laid (sim/land_em.py) |  |
| Lay the joint between a tap and its RF line as fixed copper, and fail the build on thin track on an RF net. | yes | met | taps on RF lines are planned copper; tools/route_neck_gate.py refuses a neck |  |

### guide/rf/parts-filters-and-links.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| "Absorptive" is a claim about a switch's throws. Look for what its common pin shows when nothing is selected, and which control code gives the state. | yes | open | PE42540 (U206, U207, U306, U307, U1402): what its common pin shows while it switches was not looked up |  |
| Size a jack's blocking capacitor for the charge it passes when DC is plugged in live, not only for its corner. | yes | open | OUT A and OUT B have no blocking capacitor: J201 and J301 sit on the 10 dB pad at 0 V and must get no DC (the silk says NO DC; docs/BRINGUP.md section 1). GNSS 1 and GNSS 2 (J701, J801) each have one: its charge from a live DC source is not worked out |  |
| An ESD diode at a jack with a blocking capacitor goes on the chip's side of the capacitor, at 0 V DC. | yes | open | the ESD diodes (0.05 pF, D201, D301, D101) and their side of the blocking capacitor: not looked at tonight |  |
| Ask of every RF pin what it sees at DC, and check it with a script. | yes | open | tools/pin_audit.py asks each supply pin's DC level; the RF pins' own bias was not gone through by a script |  |
| Solve the copper as laid before ordering a radio board, even where every match was computed. | yes | met | the filter rows were solved as laid (sim/as_laid_rows.py, sim/filter_bank) |  |
| A standard on a switch throw is seen only from that switch's common pin: draw which way each calibration standard faces. | no |  | no calibration standards, no power amplifier over 100 mW |  |
| Every throw of a switch that follows a power amplifier ends in a part that can take the amplifier's power, or the logic refuses that state. | no |  | no calibration standards, no power amplifier over 100 mW |  |
| A power written as an attenuator setting is one typical board's: sum the chain at each stage's minimum and maximum before a limit is a number in the ... | no |  | no calibration standards, no power amplifier over 100 mW |  |
| A synthesizer's stated output power belongs to its stated load. | yes | met | the synthesizer's output level is taken with its load (sim/budget.py) |  |
| A synthesizer with its oscillator inside cannot make a wide, unbroken sweep. | no |  | no swept oscillator |  |
| An FMCW radar's calibration path on its own board has to be chopped. | no |  | no frequency-swept oscillator and no homodyne radar; the chirp is a stored pattern |  |
| In a homodyne radar, more transmitted power can buy only more noise, so the isolation to ask for follows the power. | no |  | no frequency-swept oscillator and no homodyne radar; the chirp is a stored pattern |  |
| A fractional-N sweep that crosses integer boundaries draws lines at one Doppler frequency, and the start frequency chooses which. | no |  | no frequency-swept oscillator and no homodyne radar; the chirp is a stored pattern |  |
| LMX2491: five things its register map settles before any firmware is written. | no |  | no frequency-swept oscillator and no homodyne radar; the chirp is a stored pattern |  |
| A modulator's carrier leaks out as soon as its chain is switched on, before any signal. | no |  | no frequency-swept oscillator and no homodyne radar; the chirp is a stored pattern |  |
| Before fixing the line rate of a one-bit pattern that serves as an RF source, find where every copy of its spectrum falls against the filters' real ... | yes | met | the copies of the pattern's spectrum at 5 Gb/s are in docs (sim/onebit_spectra.py) and the stubs stand on them |  |
| Before paying for a quiet oscillator, ask the loop model which part is largest at the offsets that matter. | yes | met | sim/pll_loop.py gives each part's share |  |
| For a transmitter that is not a certified module, find the rule that authorizes the transmission before choosing the band, and read the rule's own ... | yes | met | the licence question is the owner's other job of the day; nothing on this board decides it |  |
| Two slots that feed one patch in two polarizations do not fit under it side by side: check that before solving. | no |  | no antenna on this board and no two-way link |  |
| Choose an array's size from the feed as well as from the beam. | no |  | no antenna on this board and no two-way link |  |
| Ask how far the platform leans before choosing an antenna's gain: more elements put a null inside the lean. | no |  | no antenna on this board and no two-way link |  |
| A path shared by the transmitter and the local oscillator does not cancel in two-way time transfer. | no |  | no antenna on this board and no two-way link |  |
| Slots taken in turn and simply subtracted are wrong by v x spacing / 2c: | no |  | no antenna on this board and no two-way link |  |
| A limiting receiver needs a separate signal that says "there is a pulse". | no |  | no pulse receiver; the detectors read level |  |
| Let a pulse detector's threshold follow the pulse's own peak. | no |  | no pulse receiver; the detectors read level |  |
| A log detector's output may fall only as fast as its load pulls it. | no |  | no pulse receiver; the detectors read level |  |

### guide/routing/cleanup-and-checks.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| A pass that deletes copper counts each net's pieces before and after, and puts back what parted a net | yes | met | the router's and tidy's results are counted again by tools/route_kicad_pieces.py against the run before (--base) |  |
| Solve each supply's copper as a net of resistors: one slow track can cut a pour nearly in two, and every rule check passes. | yes | met | sim/pi solves the supplies on the board's copper (dc.py --landing); to be run on the routed board |  |
| A planned track must begin and end on a pad, or the clean-up takes it for a loose end. | yes | met | planned copper is locked and the tidy leaves it |  |
| Measure the copper across a joint with everything in it, not from the tracks alone. | yes | met | tools/route_neck_gate.py opens every neck |  |
| Check every copy of a repeated block after routing, not one of each kind. | yes | met | every output channel's copper is judged on its own (route_gates.sh) |  |
| A power lane is closed by a row of vias, each of which was allowed, | yes | met | the refill keeps islands out and tools/route_pieces.py shows where a supply is parted |  |

### guide/routing/planned-copper.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Lay the long pairs by plan before the BGA's fan-out tool runs, and keep their balls out of it. | yes | met | the pairs are planned before the fan-out |  |
| A fly-by pair past chips whose P and N pins lie side by side needs a second layer. | no |  | no fly-by pair |  |
| Run the design-rule check on the planned copper alone, before the router. | yes | met | the planned board was checked alone: tools/route_gates_planned.sh |  |
| A grounded pin too narrow for a via gets a stub and a via of its own in the plan: the fill is no connection once other nets' pours surround the chip | yes | NOT | the plan leaves 30 ground pins without a way (RAIL PLAN GND LEFT in the router's log): the new run gives each fine pin a via first | tonight's run s1 |
| Lay a BGA's small analogue supplies by plan; the maze router cannot start from a via that already stands in a ball. | yes | met | the FPGA's small analogue supplies are planned |  |
| The ground vias on a grid come after the routes, and so do the ground vias beside a fast pair's change of layer. | yes | met | ground vias on a grid come after the routes (gen/gndfinal.py) |  |
| A pour copied from a reference design needs that design's land patterns as well. | no |  | no copied land pattern of the RP2350 |  |
| Copied regulator copper on a two-layer board says nothing about the inner layers of yours. | no |  | no copied land pattern of the RP2350 |  |
| A new supply line on a plane's layer cuts the plane. | yes | NOT | 1 mm supply lines cross In2 and In5 under the PHY and the pMCU and close those pins: see docs/HANDOFF_WHY_NOT_ROUTED.md | tonight's runs s1 and s2 lay them last |

### guide/routing/router-and-closure.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Use KiCadRoutingTools for what the plan leaves, before writing or extending a router of our own | yes | fixed | the board was routed with its own router only | KiCadRoutingTools runs tonight, finishing the best board (f1, f2) and from the plan (s1, s2) |
| On a crowded board, let the open router lay the filtered supply branches last, then lift and relay only the nets still open, and let KiCad decide ... | yes | fixed | the supplies were laid first | runs s1 and s2 lay the branch supplies after the near nets, or last |

### guide/routing/stackup-pours-and-fanout.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| A reference layout copied to another stack-up brings its cut-outs along. | yes | met | no cut-out is copied |  |
| JLCPCB's stack-ups for any layer count and thickness can be read from the public query behind its impedance page: | yes | met | JLC08161H-7628 is JLCPCB's own; widths are from its table |  |
| A field of vias makes one hole of the ground planes under it. | yes | open | 553 vias stand in pads and the FPGA's field has 381 balls: the planes' webs under it are to be looked at on the routed board |  |
| After routing, join every piece of the ground pour that no via or plated pad reaches, | yes | met | gen/gndfinal.py joins the pieces of the ground pour |  |
| After routing, count the pieces of each supply pour, and keep the router off the supply layers. | yes | met | In4 carries the supplies; the new runs forbid signals there |  |
| Two or three nets the router leaves open round one chip are an order of pins, not a lack of room. | yes | open | round the PHY (RTL8211FI, the same chip) three nets are the last open ones again: the order of its resistors can be changed |  |

### guide/schematic/drawing-and-netlist.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Draw a switch matrix's root sheet as its signal flow, from the plan that places the switches. | no |  | no switch matrix |  |
| KiCad paints a sheet's filled shapes in an order of its own, and all lines after them. | yes | met | the sheets have 0 touches and the netlist is compared (sch_check) |  |
| A label whose foot stands where two wires cross joins the two nets. | yes | met | the sheets have 0 touches and the netlist is compared (sch_check) |  |
| Tie a strap to the supply its limit is written against. | yes | met | each strap goes to the supply of its own chip (tools/pin_audit.py) |  |
| A pull-up on a wire that a chip's pad can pull down is divided against the pad's strongest pull-down: in reset, and for as long as its program leaves ... | yes | met | the pull-ups on the FPGA's pins are 10 k or less against its 10 to 100 uA pulls (before configuration) |  |

### guide/silkscreen/silkscreen.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| The limit is the lowest along the chain, each referred back to the jack, not the first part's. | yes | met | OUT A and OUT B carry no input limit; REF IN +16 dBm is the lowest of its chain (docs/HARNESS.md) |  |
| A printed limit must hold in every state the board can enter by itself, not only in the one it is used in. | yes | met | the printed REF IN range holds with the board off (its first part is a capacitor and a resistor) |  |
| A mark that somebody will solder by gets a gate on the finished board, not in the library. | yes | open | marks for hand soldering: only the XT30 is a candidate; polarity is printed beside it |  |
| Where a generator drops a footprint's mark for lack of room, it tries a dot for every part left with none, not only for those it dropped one from. | yes | NOT | 145 of 150 parts have a dot or triangle at pin 1 on the finished silk; U1415, U1505 and X1001 have none (Y1101 and Y1201 are crystals that may be turned) | to be drawn with the next layout |

### guide/simulation/circuit-and-system.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Before a maker's SPICE model is asked about stability, compare its open loop with the data sheet's curves where the question is. | yes | open | the models used for loops were not compared with the sheets' curves again |  |
| Put the bench in the setting the firmware uses, and tune no constant on another. | yes | open | the models used for loops were not compared with the sheets' curves again |  |
| A bench that reads a clocked model at the very clock edge races it. | no |  | no converter bench of that kind |  |
| Play recorded signals through the model, not only made ones. | no |  | no converter bench of that kind |  |
| Give a simulated event a random phase against every clock, and use causal filters. | no |  | no converter bench of that kind |  |
| Simulate the load switched off, too. | yes | open | supplies with a load switched off: not simulated |  |
| Judge a stimulus by what it was made into, and print the limit beside the error. | no |  | no scored pulses |  |
| Build the model from the finished netlist, or compare the two before quoting a result. | yes | NOT | the simulations take values from the generators' tables (gen/levels.py), not from the netlist |  |
| Run down the single wild result in thousands. | yes | met | no wild result is open |  |
| Work out each converter's loop with what a user may hang on it, not only with its own capacitors. | yes | met | fixed loads only |  |
| Short each outlet in SPICE with the copper that feeds its fuse. | no |  | no outlet, no discrete bridge |  |
| Fit a switching node's model to a published waveform before believing its overshoot. | no |  | no outlet, no discrete bridge |  |
| Look at the gates when a simulated change lowers an overshoot. | no |  | no outlet, no discrete bridge |  |
| A simulated clock rounded to whole time units is a tuning quantiser: carry the remainder. | yes | met | the PLL loop is solved in frequency, not in rounded time |  |
| What each of these found was a fault of the board, the firmware or the bench that no block's own test had shown. (a private radar receiver board, ... | no |  | a heading |  |
| Generate the bench from KiCad's netlist: | yes | NOT | no bench is made from KiCad's netlist: the largest open point beside the routing |  |
| Give every rail its regulator's own rise and its own voltage. | yes | NOT | they belong to such a bench |  |
| Firmware polls a rail's monitor up to a time limit; it does not wait a fixed time. | yes | NOT | they belong to such a bench |  |
| Run the corners of the converters' and memories' timing as whole-board runs, | yes | NOT | they belong to such a bench |  |
| A PLL's feedback goes through a real clock buffer in the model, | yes | NOT | they belong to such a bench |  |
| Block RAM that the configuration loads starts at zero on the chip and undefined in a simulator. | yes | NOT | they belong to such a bench |  |
| A model that watches for overspeed complains after several short periods, not one edge. | yes | NOT | they belong to such a bench |  |
| Strip the bench's progress marks before searching the console: | yes | NOT | they belong to such a bench |  |
| A shortened wait shortens everything. | yes | NOT | they belong to such a bench |  |
| Slowing one clock in the bench to save time breaks the models that watch it. | yes | NOT | they belong to such a bench |  |
| A bench that stops or speeds up a block during start-up hides how that block recovers. | yes | NOT | as above |  |
| Drive the net, not a name for it. | yes | NOT | as above |  |
| Take every power stage through every loss of supply: | yes | NOT | as above |  |
| An I/Q path's image is set by the tolerance of its two filters, so run the Monte Carlo on the pair. | no |  | no pair of I/Q filters: one-bit samplers |  |
| Fly the physics model with the firmware's own C, through a model of the real sensor. | no |  | no mechanics |  |
| Take a coil's sign from the solved field, never from a typed constant. | no |  | no mechanics |  |
| Start a contact simulation resting on the surface. | no |  | no mechanics |  |
| Hold a thermal model to the maker's figure for the maker's own board before believing it for yours. | yes | open | the thermal model was not held against a maker's board |  |
| Take an amplifier's heat from its efficiency curve at the power it will send, and run the model for the stack as it flies. | yes | met | the budget takes each amplifier at its operating input (docs/POWER_BUDGET.md) |  |

### guide/simulation/field-solves.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Solve a frozen copy of the board, and take a window's place from the plan, not from typed coordinates. | yes | met | tonight's judges copy the board first |  |
| On a shared computer, solve small windows of the board, two threads each, side by side. | yes | met | the solves run in windows (sim/em_region.py) |  |
| Print the smallest mesh step before the run, and end ports ON existing lines. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Check that both ends of every port touch copper, and look at every line's loss before joining anything. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Read the impedance of the model's own line before believing a small reflection, and state every S-parameter in 50 ohm. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Put a capacitor's port above the board, where the capacitor is, not between its pads in the copper's own layer. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Let the script find every node of the mesh that two nets share, and stop. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Before believing a loop's inductance, solve it with the supply's port alone: | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| A window with metal walls shorts every pour that reaches them. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Copper that nothing holds keeps a little charge for ever, so an energy criterion never ends the run. | yes | open | as above |  |
| Cut a window where the line is plain: not through an opening in the plane, and with every layer that joins its nets. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Balance the power of every solved section: a lumped port takes in whatever copper lies in its box. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| A lumped port has a reflection of its own: solve it alone, and read the waves on the line. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Solve every corner before writing a tolerance or a correction rule down. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| openEMS's far-field centre is in metres, whatever the mesh's unit, and it is more than a phase reference. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| The absorbing layer is inside the box: count the air from its inner face. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Ask for the far field at all frequencies in one call. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| If a dimension changes nothing, the model is not doing what the drawing says. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| Move the structure a fraction of a cell before tuning to a percent: the mesh may be what moves the answer. | yes | open | no field solve was made tonight; for the solves to come on the routed board |  |
| A cascade of windows knows only what one window holds: solve two neighbouring jacks in one window before you quote isolation. | yes | met | the two channels' leakage is solved as pairs of lines (sim/pair_leakage.py) |  |
| An eye from solved copper is only as good as the pins at its ends: look up each part's capacitance. | yes | met | sim/serdes_eye.py takes the pads' capacitance from the sheets |  |
| Calibrate the solver on the maker's own evaluation board before you let it move a power stage's match. | no |  | no power stage; the amplifiers are used at 50 ohm |  |
| An amplifier's S-parameter file may already hold the parts of its application circuit. | no |  | no power stage; the amplifiers are used at 50 ohm |  |
| Compare copper, not hashes, after a rebuild. | yes | met | tools/rebuild_dump.py compares copper |  |

### guide/standards/interface-standards.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| A board for other people carries published connectors, not a custom debug port. | yes | met | USB-C, RJ45, SMA, MMCX, JST-GH and microSD; the two Tag-Connect pads are for programming |  |

### guide/teaching/teaching-boards.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| "No hotter than 45 C" is a claim about the air round the board. Say which air, and ask what a blanket does. | no |  | not a teaching board |  |
| Asked for while three holiday boards were planned (2026-12-23). A request and a plan: none of | no |  | not a teaching board |  |
| these boards is built yet, so the how-to below is untried. | no |  | not a teaching board |  |
| Leave a set of big LEDs unfitted for the child and the parent to solder, and keep every one of them a part JLCPCB could have fitted. | no |  | not a teaching board |  |

### guide/verification/gates.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Also before the router, on the copper your script lays itself. | yes | met | planned copper is checked before the router (tools/route_gates_planned.sh) |  |
| The plotted copper laid over the copper that was simulated | yes | open | comes with a release |  |
| Open every copper neck under 0.1 mm and join the nets again. | yes | met | tools/route_neck_gate.py |  |
| A test that passes when its subject is missing is no test. | yes | met | the new checks fail when they find nothing to check (straps, clamps) |  |

### guide/verification/writing-checks.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| Exempt by size or by role, never by reference letter | yes | met | checks go by net class and by role (hardware/checks/roles.json) |  |
| Plant a wrong value as well as a wrong wire: a check that compares two descriptions of the circuit cannot see what only a data sheet knows. | yes | met | mfg/gate_proofs.py plants a fault for each release gate |  |
| Plant faults in the circuit model itself and count what its own check sees: what the model takes on trust, it cannot find wrong. | yes | open | faults in the circuit model itself were not planted |  |
| Measure the width of every controlled-impedance line on the finished board against the stack-up's own table; design rules only know a minimum. | yes | met | width by class is measured on the board: 155 mm of 0.15 mm and 191 mm of 0.17 mm on the RF class are planned inner lines |  |
| "Every jack can reach every jack" does not check a switch matrix: compare every throw with the firmware's table. | no |  | no switch matrix |  |
| A step that only prints its numbers is not a check. | yes | met | each gate has an exit code |  |
| An input that floats only in some states passes every netlist check. | yes | open | inputs that float in some states: not walked tonight |  |
| Processes that share a cache file must write it whole or not at all: | yes | met | tools/jlc_api.py writes to its own name and replaces |  |
| A table of names inside a check is itself checked: a key that matches nothing fails. | yes | met | the straps' table fails on a name that is not in the netlist |  |
| Start a simulated board as a person does: cold, and at once. Make its readings as late and as few as the chip's. | yes | open | the simulated board starts warm |  |
| A parts list checked against itself passes whatever it says. | yes | met | the release compares the BOM with the placement list (bom_cpl gate) |  |
| A supply-state check must model what the other board drives, and the milliseconds in which this board's own supply is still rising. | yes | open | states of the first milliseconds are not modelled |  |
| Give the model a state for each moment of power-up: "3.3 V is up and the supplies it switches on are not yet", | yes | open | states of the first milliseconds are not modelled |  |
| Before a design gets its first 0 ohm link or not-fitted option, run the whole build on one. | yes | met | the build has 16 do-not-fit parts and passes |  |
| DRC's `connection_width` says a neck is thin, not whether anything needs it. | yes | met | tools/route_neck_gate.py; 7 connection_width reports on hardware/ |  |

### guide/working/with-the-owner.md

| rule | applies | met | evidence | changed |
|---|---|---|---|---|
| One conversation that plans several boards is kept whole in a `shared/` directory that is byte for byte the same in each board's repository. | yes | met | docs/PARITY.md does it for the two DroneChirp repositories |  |
| In a repository that will be public, a prompt that names a private project is logged with the name replaced, and the owner is told. | yes | met | no private project is named |  |
| Before a first order, say what rev A is worth if it misses: Jason sets the quantity from that. | yes | NOT | what rev A is worth if it misses was never written for this board: a question for the owner |  |
