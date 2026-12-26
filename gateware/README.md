# DroneChirp-ECP5 gateware and firmware

The FPGA design, the bare-metal firmware and the host tool of DroneChirp-ECP5 (`../PLAN.md` sections 3.1, 4 and 5):
an LFE5UM5G-45F-8BG381C (or the -25F in the same footprint) whose DCU0 drives two raw 5 Gb/s lanes into the pod's
retiming flip-flops from pattern RAMs, takes the two 1-bit GNSS samplers back on the same DCU's receivers, captures
them into the SDRAM (raw or through a GNSS DDC), and is run over Ethernet by a VexRiscv. Everything is built with the
open toolchain (Yosys, nextpnr-ecp5, ecppack) and LiteX.

**Status (the build of 2026-12-25): simulated and built; never run on hardware** (no board exists
yet).

| | |
|---|---|
| Testbenches (Icarus Verilog) | **all pass** (`./run_tests.sh`): pattern player 43/43, datapath (PPS start, phase registers, lag checkers) 19/19, the start control's registered compare 19/19 (cycle for cycle against the old one), the board's SerDes polarity 11/11, gearboxes 6/6, capture path 10/10, DDC 3/3, in-flight monitor 6/6 (bit-exact, a modelled filter through a 1-bit quantiser recovered line by line), clock meters and TRIG OUT 13/13, WDT_KICK's kicker 9/9, the block RAMs' gate around every reset (2026-12-25, section 20; the gateware before it fails) |
| Host tool and firmware on a PC | **54/54** (`tools/test_dctx_ecp5.py`): the real command server, pattern packing, eye scan, capture readout, config, clocks, TRIG OUT, the monitor's lines and the delay word's I2C order (a TCA6416A model), over UDP, against a model of the board; since 2026-12-01 (section 19) the flash map's guard and the golden region's block protection, the pMCU reset's hold-off while BOOT_OPT says WAITING, the pMCU's reflash through its ROM bootloader (a model of it) and the watchdog's kicks and arming; since 2026-12-25 `memcheck`, and the block RAMs shut before the pMCU is reset |
| Bitstreams | the 45F at 5 Gb/s (312.5 MHz x16; DCU1 snapshots, one GNSS DDC, meters, TRIG OUT; the board's pins of 2026-11-26 02:02, the delay word over I2C, the rp8 polarity, WDT_KICK and PMCU_BOOT0): **timing met** (2026-12-25 19:43, with the memory gate; seed 7: dp 127.6 of 125 MHz, sys 72.9 of 62.5; the build of 2026-12-24 had dp 137.2; seeds 3 and 5 were stopped unrouted after 45 min), 76 % of the LUTs, 96 of 108 BRAM, **7 global clocks of the 8 allowed** (`docs/BUILDS.md`). The meters of the recovered clocks (rx0, rx1, mon_rx) are left out for that; the pins of the SDRAM's and flash's data and of CLK25 have their clamps on. The board is 45F only: the 25F variant is retired (its notes are in BUILDS.md). The 3.75 Gb/s and fabric-PLL variants are not rebuilt since Prompt 40 |
| Firmware | builds for the SoC (41 kB, with libliteeth's DHCP client); boots from the SPI flash through the LiteX BIOS; nothing transmits at power-up (P23) |
| On hardware | nothing yet: section 14 lists what to check first |

## Contents

1. [Quick start](#1-quick-start)
2. [Files](#2-files)
3. [Clocks and the datapath](#3-clocks-and-the-datapath)
4. [The DCU in raw mode at 5 Gb/s](#4-the-dcu-in-raw-mode-at-5-gbs)
5. [The pattern player](#5-the-pattern-player)
6. [PPS, the sample counter and the start](#6-pps-the-sample-counter-and-the-start)
7. [RX capture and the GNSS DDC](#7-rx-capture-and-the-gnss-ddc)
8. [The delay chip and the eye scan](#8-the-delay-chip-and-the-eye-scan)
9. [Telemetry: the clock meters and TRIG OUT](#9-telemetry-the-clock-meters-and-trig-out)
10. [The in-flight monitor](#10-the-in-flight-monitor)
11. [The SoC, its builds, timing and utilisation](#11-the-soc-its-builds-timing-and-utilisation)
12. [Register map](#12-register-map)
13. [The UDP protocol, the firmware and the host tool](#13-the-udp-protocol-the-firmware-and-the-host-tool)
14. [What was verified, what was not, and what to check first](#14-what-was-verified-what-was-not-and-what-to-check-first)
15. [The pin plan](#15-the-pin-plan)
16. [Risks and open questions](#16-risks-and-open-questions)
17. [The delay word over I2C (done, 2026-11-26)](#17-the-delay-word-over-i2c-done-2026-11-26)
18. [ALERT_N and MON_SEL leave the FPGA (2026-11-27)](#18-alert_n-and-mon_sel-leave-the-fpga-2026-11-27)
19. [First-bitstream safety: WDT_KICK, PMCU_BOOT0, the pMCU's bootloader, the flash map (2026-12-01)](#19-first-bitstream-safety-wdt_kick-pmcu_boot0-the-pmcus-bootloader-the-flash-map-2026-12-01)
20. [The block RAMs on the DCU's clock are shut around every reset (2026-12-25)](#20-the-block-rams-on-the-dcus-clock-are-shut-around-every-reset-2026-12-25)

## 1. Quick start

```bash
cd ~/pcbs/DroneChirp-ECP5/gateware
. ./env.sh                         # LiteX from the ECP5-2ADC-2DAC tutorial's tree, the oss-cad-suite, the RISC-V gcc
./run_tests.sh                     # every testbench and the host tests (some minutes)
$PYTHON build.py                   # 45F, 5 Gb/s: LiteX, the BIOS, Yosys, 8 nextpnr seeds, ecppack (about 12 min)
$PYTHON build.py --variants 45F_3g75,25F_5g --parallel 4
make -C firmware SOC=../build/45F_5g             # firmware/build/45F_5g/firmware.fbi
```

**Nothing is installed.** `env.sh` puts the tutorial tree's packages (`~/tmp/ecp5-2adc-2dac-tutorial/tools/litex`:
litex, migen, liteeth, litedram, liteiclink, litespi, litei2c, the VexRiscv and picolibc data) on `PYTHONPATH` and
uses that tree's venv (`tools/venv`, which has LiteX's dependencies: pyyaml, meson, ninja) as `$PYTHON`; each path can
be overridden (`LITEX_TREE`, `LITEX_VENV`, `RISCV_GCC`, `OSS_CAD_SUITE`). Builds use 16 of the 32 cores at most.

**Load** (the FT2232H's channel A is JTAG):

```bash
openFPGALoader -c ft2232 build/45F_5g/gateware/dronechirp.bit                         # into the FPGA (until power-off)
openFPGALoader -c ft2232 -f build/45F_5g/gateware/dronechirp.bit                      # into the flash at 0
openFPGALoader -c ft2232 -f -o 0x200000 firmware/build/45F_5g/firmware.fbi            # the firmware
```

The flash (W25Q128JV, 16 MB; `soc.py` `FLASH`, `docs/RECOVERY.md` 1):

| Offset | What |
|---|---|
| 0x000000 | the bitstream (2 MB) |
| 0x200000 | the firmware's boot image (768 kB; the BIOS checks its length and CRC and copies it to the SDRAM) |
| 0x2C0000 | a pMCU image for `firmware/recover.c` (256-byte header, up to 126 kB) |
| 0x2F0000 | the config |
| 0x300000 | 176 pattern slots of 64 kB, to 0xDFFFFF |
| 0xE00000 | **the golden region**, block-protected in the flash (BP2:0 = 100) and refused by the firmware: the golden bitstream, its firmware at 0xF80000, a pMCU image at 0xFC0000, the jump block at 0xFFFF00 |
The serial console (FT2232H channel B) runs at 3,000,000 baud (`litex_term /dev/ttyUSB1 --speed 3000000`; the BIOS
also boots a firmware over it with `--kernel`).

Then, from the PC (P24: the board asks DHCP first and falls back after about 10 s to 192.168.10.50; UDP port 7000; Etherbone is static, 192.168.10.150:1234):

```bash
python3 tools/dctx_ecp5.py info --pod
python3 tools/dctx_ecp5.py pattern load ~/pcbs/DroneChirp-TXR/sim/patterns_instrument/CHORD_5g.txt -l 0
python3 tools/dctx_ecp5.py eyescan --apply --enable-tx      # centre the flip-flops' eye (section 8)
python3 tools/dctx_ecp5.py txen on --pod && python3 tools/dctx_ecp5.py start --at pps
python3 tools/dctx_ecp5.py rxsel gnss && python3 tools/dctx_ecp5.py capture start --source ddc --words 200000
python3 tools/dctx_ecp5.py capture read -l 0 -o lane0.bin
```

## 2. Files

| File | What it is |
|---|---|
| `env.sh` | the environment (above) |
| `pinmap.py` | **the one place a ball is chosen**: `PIN_FILE` names the pin plan (the board's `../build/fpga_pins.json`); `NETS` maps LiteX signals to the board's net names; `check()` refuses a plan that breaks a rule the gateware needs (section 15) |
| `pins_provisional.json`, `tools/make_provisional_pins.py` | since 2026-11-26 a copy of the board's plan (`../build/fpga_pins.json` of 02:02). The provisional plan the gateware was first built against (real CABGA381 balls common to the 45F and 25F) is `build/history/pins_provisional_original_2026-11-25.json`, which the tool regenerates |
| `dc_platform.py` | the LiteX platform: what each signal is electrically |
| `dcu_raw.py` | **both DCU0 channels raw**: one DCUA, liteiclink's parameters, PLL solver, gearboxes; the reset sequencing; the SCI master; every parameter with its TN-02206 register (section 4); also DCU1 with one channel on DCU0's clocks (the monitor) |
| `soc.py` | the SoC (section 9); `build.py` builds variants over several seeds and writes `build/<variant>/report.json` |
| `litex_reuse.py` | copied from the ECP5-2ADC-2DAC tutorial's running SoC: its RGMII preamble fix and its SDRAM clock-phase stepper |
| `cores/patplayer.py` | the pattern player (section 5) |
| `cores/timing.py` | PPS sampling and edges, the sample counter, the start control (section 6) |
| `cores/lagchk.py` | the loopback lag checker (section 8) |
| `cores/datapath.py` | both lanes, the timebase, the phase registers, and their CSRs with every clock crossing |
| `cores/capture.py`, `cores/ddc.py` | RX capture into the SDRAM; the GNSS DDC (section 7) |
| `cores/podio.py` | the pod's S lines, the frequency meters (the MC100EP196B's word is an I2C write since 2026-11-25: `firmware/delay.c`) |
| `cores/clkmon.py`, `cores/trigout.py` | the clock meters, TRIG OUT (section 9) |
| `cores/memgate.py` | the read enable of the block RAMs on the DCU's clock: off before every reset, on after the lock (section 20) |
| `cores/wdt.py` | WDT_KICK's kicker for the MAX6369 on PROGRAMN: a 60 s boot grace, then only on the firmware's 2.15 s leases (section 19) |
| `cores/monitor.py`, `tools/monlib.py` | the in-flight monitor and its host side: coefficients, the coherent grid, the bit-exact model, the lines (section 10) |
| `sim/` | the testbenches (`run_*.py` drive Icarus and judge; `tb_*.v`) |
| `firmware/` | the bare-metal C: `main.c` and `hw_soc.c` (the SoC), `cmd.c` (the command server), `patterns.c`, `eyescan.c`, `pmcu.c`, `config.c`, `lanes.c`, `clocks.c`, `delay.c` (the MC100EP196B's word through the TCA6416A U107, shared by the SoC and the PC model), `memcheck.c` (the patterns' and the NCO tables' RAMs against what they should hold; `nco_table.h`), `safety.c` (the flash map's guard, the golden region's block protection, the watchdog's kicks), `recover.c` (the pMCU's ROM bootloader client); `proto.h` is generated; `sim/` runs it on a PC, with `sim/stm32_bl.c` a model of the pMCU's I2C bootloader |
| `tools/proto.py` | **the UDP protocol**: one definition for the firmware (`firmware/proto.h`) and the host |
| `tools/dctx_ecp5.py`, `tools/test_dctx_ecp5.py` | the host tool (dctx.py's commands, over UDP) and its tests |
| `tools/patlib.py` | pattern files and the RAM layout (the reference the C mirrors) |
| `tools/podi2c.py` | DroneChirp-TXR's pMCU register map and telemetry decoding, copied unchanged |
| `tools/dcu_smoke.py` | the first DCU-only build (the toolchain check) |
| `tools/dcu_report.py`, `tools/regmap.py`, `tools/build_table.py`, `tools/core_sizes.py` | generate `docs/DCU_PARAMETERS.md`, `docs/REGISTERS.md`, `docs/BUILDS.md`, `docs/CORE_SIZES.md` |
| `tools/ebr_ports.py` | every block RAM port of a build with its clock and enable; `build.py` stops if one that reads on `dp` has no gate (section 20) |
| `tools/lpf_compare.py` | a build's LPF against the board's `dronechirp_ecp5.lpf`, ball for ball (section 15) |
| `run_tests.sh` | every test (`sim/run_wdt.py`: the kicker; `sim/run_memgate.py`: the memory gate) |
| `RECORDER_PLAN.md` | the GNSS recorder's design, the 45F's resource split, the board's recorder pins (the next task) |
| `brain1_patch/brain1_s4_s5.patch` | the Brain-1 pod gateware's REF_MON counter (S4) and TRIG OUT (S5), for DroneChirp-TXR (section 9) |

## 3. Clocks and the datapath

| Domain | Frequency (5 Gb/s) | From | Runs |
|---|---|---|---|
| `sys` | 62.5 MHz | the 25 MHz oscillator, EHXPLLL (VCO 500 MHz) | VexRiscv, the bus, LiteDRAM, LiteEth's MAC, all CSRs |
| `sys_ps` | 62.5 MHz | the same PLL, phase-stepped | the SDRAM's clock pin only (the BIOS levels it at every boot) |
| `eth_ref`, `eth_rx` | 125 MHz | the PLL; the RTL8211F's RXC | the RGMII PHY |
| `dp_full` | 250 MHz = line rate / 20 | DCU0 channel 0's TX clock (FF_TX_PCLK) | **only the gearboxes** (two TX, two RX) and the PPS samplers' first registers |
| `dp` | 125 MHz = line rate / 40 | CLKDIVF /2 of `dp_full` | everything else of the datapath: 40-bit words |

At most eight global clocks (a nine-global ECP5 design built and did not run; `build.py` MAX_GLOBALS). The build of
2026-12-01 has ten, because the three recovered-clock meters took one each; they are left out since 2026-12-24.

**Both lanes, TX and RX, run on one clock.** Channel 0's TX clock drives both channels' FPGA-bridge TX FIFOs and
both channels' RX FIFO read ports. TN-02206 10.6-10.7 and register CH_1F (`sel_sd_rx_clk` = 1) make the RX bridge
FIFO a phase-shift FIFO between the recovered clock and the fabric clock. That is legitimate here because every
receive stream is frequency-locked to the TX PLL: the GNSS samplers and the flip-flops are clocked by the LMX2572's
5 GHz, which also makes the refclk. So the RX data land in `dp` with no fabric CDC, and RX word `count` carries RX
samples `40 count .. 40 count + 39`. (`soc.py --rx-clock recovered` builds the fallback: each RX on its own
recovered clock, crossed into `dp` by an elastic FIFO; two more globals.)

**Bit order** (TN-02206 7.5 and 14.2: the LSB of a 10-bit byte and of a 20-bit word goes first; with 2:1 gearing
bits 0-9 are the first byte; liteiclink's gearboxes send bits 0-19 of a 40-bit word first): **bit 0 of a `dp` word
is the first bit on the wire**, and bit 0 of a received word the first received. `sim/run_gearbox.py` proves the
gearboxes keep that order at both phases a CLKDIVF can take.

**The 250/125 MHz crossings** (the gearboxes' toggle-phase detection) are reported by nextpnr but not checked against
a constraint: `build.py` fails a build whose `dp`/`dp_full` crossing delay exceeds 2.0 ns (half the 4 ns period,
the rest for CLKDIVF's insertion delay). Built: 0.97-1.20 ns.

## 4. The DCU in raw mode at 5 Gb/s

**Does the open flow support the DCU in this mode? Yes, with one untested corner.**

- **Trellis and nextpnr-ecp5 (0.11.1-83) know the DCUA cell and 258 of its configuration words** (Trellis
  `tiledata/DCU*/bits.db`: every documented and undocumented CMU, DCO, termination, driver, gearing and clock-mux
  setting). `tools/dcu_report.py` reads the built bitstream back: **every one of the 104 parameters `dcu_raw.py` sets
  is in every bitstream as set** (`docs/DCU_PARAMETERS.md`, the table against TN-02206 1.8's register map). Four
  Clarity attributes have no bits and are ignored by the flow: `D_TX_MAX_RATE`, `CHx_CDR_MAX_RATE`, `CHx_PROTOCOL`,
  `CHx_TXAMPLITUDE` (the amplitude is set by the driver slices, which do have bits).
- **liteiclink's SerDesECP5 with these DCU settings has run 5 Gb/s on silicon** (LFE5UM5G-85F, ECPIX-5: a 40-bit
  loopback of 1.5e10 symbols without an error and a USB 3 device; its commit 939f4ad), **but from a 250 MHz fabric
  PLL at x20.** This board runs **312.5 MHz x16 from the dedicated REFCLKP/N_D0 pins (EXTREFB)**. Nobody has recorded
  x16 at 5 Gb/s in the open flow, and the undocumented TX PLL and CDR values (`D_CMUSET*`, `CHx_DCO*`) come from a
  10BSER sample of unrecorded rate. 312.5 MHz is inside DS-02012 Table 3.29's 50-320 MHz and at the top of Clarity's
  27-312.5 MHz. The cheapest check before the board is a diff against Diamond's values (`../docs/TO_FETCH.md` item 2).
- **Why not liteiclink's SerDesECP5 class as is** (its own manual, "Limitations"): one DCUA holds both channels of
  a DCU, and SerDesECP5 instantiates a whole DCUA per channel, so ch0 and ch1 of DCU0 cannot be two instances; and it
  gives each channel its own TX and RX clocks (eight globals for two lanes in its 40-bit mode). `dcu_raw.py` builds
  one DCUA for both channels from liteiclink's PLL solver, parameter set, SCI access and gearboxes.

**What this design sets differently from liteiclink** (all in `dcu_parameter_table`, each with its TN-02206 register):

| | here | liteiclink | why |
|---|---|---|---|
| `CHx_WA_BYPASS` | 1 | 0 | raw data must never be re-aligned on a chance comma; word-aligner latency 0 (Table 11.1, R4) |
| `CHx_ENABLE_CG_ALIGN` | 0 | 1 | no comma alignment at all |
| `CHx_LSM_DISABLE` | 1 | 0 (1 with OOB) | no link state machine |
| `D_SYNC_LOCAL_EN` + `D_FFC_SYNC_TOGGLE` | 1, toggled after TX init | OOB only | restarts both serializers at bit 0 together (TN-02206 8.9: lane-to-lane skew) |
| FF_TXI_CLK, FF_RXI_CLK | ch0's TX clock, both channels | each channel's own | one clock domain (section 3) |
| reset sequencing | 2^20 sys cycles (16.8 ms) of uninterrupted lock before each release | 1024 cycles | Lattice's extended reset logic (FPGA-PB-02001: Tplol = Tcdr = 2^20) |

**The risks at 5 Gb/s, in order:**

1. **The x16 multiplier at 312.5 MHz is unproven in the open flow** (above). If the TX PLL will not lock or the eye
   is poor, the fallbacks are, in order: the Diamond-derived analog values; 250 MHz x20 (one line in `soc.py`
   `RATES`; the coordinator found the LMX2572 cannot make it with its delay); 3.75 Gb/s (the fallback build:
   234.375 MHz x16, the LMX2572's CHDIV16 of 3.75 GHz, so the multiplier stays x16 and 20 is not needed).
2. **The RX CDR's jitter tolerance is specified only to 3.125 Gb/s** (DS-02012 Table 3.25 has "TBD" at 5 Gb/s for
   the TX output jitter too). The loopback and the GNSS samplers deliver clean, frequency-locked NRZ; the eye scan
   (section 8) measures what the receiver makes of it.
3. **The TX FIFO's latency changes at each TX reset.** With 2:1 gearing the TX phase-shift FIFO cannot be bypassed
   (TN-02206 Table 10.1 note 1); its latency is 1-5 word clocks (TN-02206 Table 11.1 T1; DS-02012 Table 3.26 says
   5-7), 4 ns each at 5 Gb/s (with gearing the interface runs at half the byte clock, TN-02206 10.1; this text said
   2 ns until 2026-12-25). The PPS start is deterministic in the fabric (section 6), the wire's offset is not.
   **The loopback lag does not measure that offset** (corrected 2026-12-25; this text said it did).
   - The lag is the transmitter's place, plus the wires and the flip-flop, plus **the receiver's own place**: its
     FIFO also takes 1-5 word clocks (Table 11.1, R7), and its deserializer starts on any bit, with the word aligner
     bypassed.
   - Every restart of the transmitter restarts both receivers too. So a new lag may be a new transmitter, a new
     receiver or both, and lane 0's lag less lane 1's does not give OUT A against OUT B.
   - Between two restarts, a lag that moves does show that something moved.
   - Unknown until a board runs: whether the two lanes' FIFOs start alike, and what `D_FFC_SYNC_TOGGLE` leaves.
     Both lanes share one TX PLL, so whole bits are expected between them, no fractions.
   - Also unknown: on which place `dp` itself starts against the reference and the PPS after a TX PLL restart. The PPS
     tag is taken in `dp` and follows it, in steps of 2 ns.
   - The pod's bench test found the same class of problem on its GTPs (2026-12-24): two places 2.67 ns apart, or five
     1.07 ns apart with the pod's own dividers, a new one after each transmitter reset, unseen by its host tool.
   - The measurement that settles it, and the cure proposed: `../docs/BRINGUP.md` section 3a.
4. **The RX-on-TX-clock scheme rests on the frequency lock** (section 3). A receive source not locked to the
   LMX2572 (a test signal from elsewhere on DCU1's MMCXs) must not use it.
5. **The CLKDIVF crossing is checked by bound, not by constraint** (section 3).

## 5. The pattern player

`cores/patplayer.py`, one a lane, in `dp`.

- **Any length N from 40 to 409,559 bits on the 45F** (163,759 on the 25F). The RAM (10,240 x 40 bits, 25 DP16KD
  a lane on the 45F) holds the pattern's periodic extension: word w bit b = P[(40 w + b) mod N], for w = 0 .. K+1,
  K = N div 40. The 40 bits starting at any position p are then bits s..s+39 of {word q+1, word q} (q = p div 40,
  s = p mod 40) with no wrap inside, so each cycle needs one RAM read (word q+1; the low word is the previous
  cycle's high word, or the cached word 0 after a wrap) and an 80-to-40 barrel shift. The position steps
  p -> (p + 40) mod N: q+1, or q = 0 and s = (s - r) mod 40 at a wrap (r = N mod 40). The host tool and
  the firmware pack files into that layout (`tools/patlib.py`, `firmware/patterns.c`; the tests prove the two agree
  word for word on CHORD_5g.txt and on a 12,345-bit pattern).
- **The first bit of the file is the first bit on the wire** (sections 3 and 5's testbench).
- **Sources:** the pattern RAM, PRBS-7/15/31 (liteiclink's PRBSTX), a fixed 40-bit word, zeros.
- **TX_EN gates it in the fabric and at the flip-flops:** one request bit (`podio_control.tx_en`) drives the TX_EN
  ball and zeroes both lanes' words in the fabric when off (INTERFACES_POD.md 3.4). The ball goes high only while the
  DCU's TX is ready **and a lane plays data** (a pattern running, or a PRBS or fixed word; the board's INTERFACES.md
  6: "TX_EN low until the pattern player runs"), unless forced. The firmware's power-up source is zeros.
- **Start phase:** `laneN_start` = (q0, s0): the first word's bit 0 is pattern bit p0 = 40 q0 + s0 (the "phase
  register"). `pos` reports the position of every word; `wrap` marks bit 0 (TP0 on SPARE3_0 is the pattern marker,
  for a scope).
- **Load:** through `datapath_pat_*` (address with auto-increment; read-back), while stopped.
- **Simulation** (`sim/run_patplayer.py`, 43 cases): CHORD_5g.txt (25,600 bits) and A-D_5.txt (8000) from
  DroneChirp-TXR; random patterns of 40, 41, 79, 80, 81, 119, 997, 1000, 12345 and 409,559 bits; start phases at 0,
  the last bit, the start of the last word and random; stop and restart; every bit checked in wire order, `pos` and
  `wrap` checked; the first word 8 dp cycles after the start pulse; and a planted bug (the bit order reversed in the
  check) caught.

## 6. PPS, the sample counter and the start

`cores/timing.py`.

- **The sample counter** is the `dp` cycle count `count` (48 bits): TX word `count` carries line bits
  40 count .. +39, RX word `count` RX samples 40 count .. +39 (each plus a constant latency).
- **Each PPS input** (the GPSDO's 1PPS on `PPS_GPSDO`, the ZED-F9P's TIMEPULSE on `PPS_F9P`) is sampled four times a
  dp cycle, 2 ns apart (an IDDRX1F on the 250 MHz clock, then the same toggle gear as the RX words). An edge is a
  0 -> 1 step whose next 4 cycles are all high (a shorter glitch is rejected), then a hold-off (default 1 ms).
  **Latched at each edge, per input:** the edge's `count` and quarter (so RX sample 40 count + 10 quarter, give or
  take the sampler's fixed latency), the interval since the previous edge (500,000,000 quarters a second at
  5 Gb/s), the edge count, and **each lane's pattern position on the player's output in the detection cycle** (the
  pod's PPS phase registers, INTERFACES_POD.md 3.7 and 4).
- **The start** (`StartControl`): both players start on one pulse, in the same `dp` cycle: at once, at the next edge
  of either PPS input, or when `count` reaches a target (for a start agreed between boards). `start_count` records
  it; the first word (position p0) leaves the player 9 cycles later. The target's 48-bit compare is registered, one
  cycle early against count + 1 (2026-11-26, section 17): the start still lands on the target count.
- **Determinism:** the start is deterministic to the `dp` cycle (8 ns) against the PPS as sampled, and the quarter
  says where in that cycle the edge fell. The wire adds the DCU's latency: expected to be fixed between TX resets, and
  new after each one, by an amount that nothing in the gateware measures (section 4, risk 3).
- **Simulation** (`sim/run_datapath.py`, 19 checks): the start fires on the PPS edge, both lanes' first words in one
  cycle and exactly LATENCY + 1 after the pulse, each the right pattern from its p0; edges, quarters and intervals
  exact; a 2-cycle glitch ignored; the F9P input stamped independently; the phase registers equal the streams'
  positions at five detections; a start at a target count fires at that count.
- **The registered compare** (`sim/run_startctl.py`, 19 checks): cycle for cycle against the old combinational
  compare, with the counter's wrap, targets 0 and 1, a past target, re-arms and a dp reset (section 17).

## 7. RX capture and the GNSS DDC

**Capture** (`cores/capture.py`), both lanes, one trigger (the same four as the start):

- keep one sample in `decim` (1, 2, 4, 5, 8, 10, 20, 40), pack them into 40-bit words, through a 2048-word block-RAM
  FIFO (1024 on the 25F) into a LiteDRAM DMA writer of its own (a 16-bit crossbar port);
- **the SDRAM image is the kept samples as one bit stream, LSB first** (kept sample i at byte i // 8, bit i % 8),
  kept sample i being RX sample 40 start_count + decim x i: lane 0 at SDRAM offset 16 MB, lane 1 at 24 MB, 8 MB each;
- **bursts:** the SDRAM takes about 0.85 Gb/s, so decim 1 (5 GS/s, both lanes 10 Gb/s) fills the FIFO in about 18 us
  a lane (both lanes) or 20 us (one); decim 20 (250 MS/s: GNSS L1 1559-1606 MHz folds to 59-106 MHz, inside one
  Nyquist zone) streams both lanes until the 8 MB are full (0.27 s); an overflow stops the capture with every word
  before it intact, and is reported;
- read out over UDP (`capture read`), 1024 bytes a packet, any lost packet asked for again.
- **Simulation** (`sim/run_capture.py`, 10 checks): every decimation bit for bit against the input with a port that
  stalls 10 % of the time, the DDC source, and an overflow with the port stalled 60 %.

**The GNSS DDC** (`cores/ddc.py`): GATEWARE.md 2.2's structure, re-derived for 5 GS/s, **reduced to fit**:

| | GATEWARE.md (the pod, 187.5 MHz x 20 samples) | here (125 MHz x 40 samples) |
|---|---|---|
| stage 1 | exact one-bit mix and a triangle window over 40 samples, 7 ROMs of 6 bits, no multipliers | **the same, over 80 samples: 20 ROMs of 4 bits (an ECP5 LUT4) for I and Q, no multipliers** |
| rotation | one complex multiply a word, 32-bit NCO, 1024 x 13-bit table | **the same** (1024 x 14-bit, 4 MULT18X18D); retunable: the NCO step alone moves the channel within the window's pass band (B1I -0.4 dB, G1 -1.3 dB) |
| CIC | order 4, R 15 or 5 | **order 4, R 10: 12.5 MS/s complex** |
| FIR | 41-47 taps, droop compensation, decimation by 2-3 to 6.25 MS/s | **left to the ground** (the CIC alone: alias rejection 49 dB at the L1 channel's edges, droop -2.5 dB at +-2.6 MHz) |
| output | 2-bit I/Q, three channels (L1, B1I, G1) a lane | **4-bit I/Q (saturating, a register picks the bits), one channel a lane** |
| also | the TX-synchronous canceller, the injection fold | not done |

Its output goes into the capture path (`capture start --source ddc`): 5 complex samples a 40-bit word, 25 Mb/s a lane.
**Resources** (`docs/CORE_SIZES.md`, Yosys alone): about 2,000 LUT4 equivalents, 2,041 FF, 2 DP16KD and 4 MULT18X18D a
lane; in the 45F build see section 9. **Simulation** (`sim/run_ddc.py`): bit-exact against a Python model of the
pipeline over 3,999 outputs; the packed words exact; and, independently of the model, a one-bit input of a tone
1 MHz above the channel centre (in noise) comes out at +1.0003 MHz with its image 60 dB down.

## 8. The delay chip and the eye scan

**The MC100EP196B** (U105) sits between the LMX2572's RFoutB and the LMK1D1204, so its word moves the DCU's refclk,
hence the TX data, against the flip-flops' 5 GHz clock: about 10 ps a step, 1024 steps.

**Its word is an I2C write** (since 2026-11-25; section 17), not FPGA balls.
- **The expander:** a TCA6416A (U107) at **0x20 on the PMCU bus** (PMCU_SCL/SDA). It shares the bit-banged master
  with the pMCU at 0x31 (`docs/INTERFACES.md` 2).
- **Its ports:** P00-P07 D0-D7, P10-P11 D8-D9, P12 LEN (low transparent, the rising edge latches: onsemi's data
  sheet), P13 SETMIN, P14 SETMAX. P15 FTUNE is kept 0 (its 4.7 k is DNP). **P16 is MON_SEL** since 2026-11-27, the
  monitor's RF switch (section 18); P17 is spare and kept 0.
- **The code:** `firmware/delay.c` implements `hw_delay_*` over `hw_i2c_write1`/`hw_i2c_read1`. These take a 1-byte
  command; libbase's `hw_i2c_write`/`read` send the pMCU's 2-byte sub-address. The SoC and the PC model compile the
  same `delay.c`.
- **Gone from the gateware:** the `Delay196` core, its `delay_*` CSRs and the FTUNE PWM.

How `delay.c` drives it (the TCA6416A data sheet, SCPS194F 8.6: registers in pairs, a second byte goes to the
other register of the pair, each byte acts at its own ACK):
- **Off** (after configuration, and until the firmware enables it): configuration 0x06 = 0x07 = **0xFF**, every port
  an input. The board pulls every line low, so the chip is not driven and is transparent at D = 0 (the minimum).
  - The firmware enables it once the pMCU reports its PLL locked (the board's rule: the chip's supply may come up
    after the FPGA). `delay --enable force` overrides that on the bench.
- **Enable, three transfers:**
  1. the output registers: 0x02 = D7..D0, 0x03 = {D9, D8} with LEN low;
  2. the configuration: 0x06 = 0x07 = 0x00, every port an output;
  3. 0x03 again with LEN high.
  - The outputs power up as 0xFF, so writing them first means no port is ever driven high on the way.
  - LEN rises in a write of its own. Section 17's first plan raised it in step 1, so it would have risen at the same
    ACK as D8 and D9 were first driven: a race against the chip's 200 ps setup time.
  - An enable on a chip already on repeats the sequence, so `DELAY enable=1` also recovers an expander that lost its
    registers.
- **A set** (`hw_delay_set`), two transfers:
  1. 0x02 = D7..D0 while LEN still holds the old word (no effect yet), then 0x03 = {LEN 0, SETMAX, SETMIN, D9, D8}
     (one transfer, the register pair);
  2. 0x03 with LEN 1: its rising edge latches the word, with D settled about 90 us before it.
  - LEN opens at the same ACK as D9 and D8 change, so the chip goes from the old word to the new one in one step.
  - Section 17's first order (0x03 with LEN low, then 0x02) would pass a mixed word for about 90 us whenever D9-D8
    change: 511 -> 512 would pass 767, a 2.5 ns jump of the DCU's refclk.
  - About 0.7 ms a set at libbase's 100 kHz (`I2C_FREQ_HZ`). Each transfer is retried once (each is idempotent).
- **Read back:** `hw_delay_value` is the word the firmware holds (kept while off). `hw_delay_applied` reads the input
  ports (0x00/0x01), the pins as they are: 0 while off, 0xFFFF (the host prints "unreadable") if U107 does not
  answer. `hw_delay_busy` is always 0.

**The loopback lag checker** (`cores/lagchk.py`, one a lane) compares the received words with a 64-word history of
the words that lane sent, so it works for any pattern or PRBS and needs no copy of the pattern RAM. It searches the
lag one bit at a time (about 13 dp cycles a wrong lag; 54 us for a 520-bit loop) and restarts 2 bits below the last
lock, so an eye-scan step that moves the lag by one bit re-locks within a few candidates. It locks normal or
inverted (a polarity swap), **refuses a stream with under 1/8 or over 7/8 ones** (a muted flip-flop's zeros match
zeros at every lag: the first version locked on them and would have shown a false clean eye), counts bits, bit
errors and errored words, and drops lock on a block with over a quarter of its bits wrong or with no activity.
Its search FSM runs in `dp`, with the pipeline it steers. Until 2026-11-26 it ran in migen's default `sys`
domain: an unsynchronised crossing between unrelated clocks in hardware, hidden in the testbenches (section 17).

**Polarity (the rp8 netlist, 2026-11-26):** the board swaps TX0's and TX1's pairs (at C201/C202, C301/C302). The
gateware undoes this at DCU0's inputs: `Lane.tx_pins` = NOT `tx`, from `dc_platform.SERDES_INVERT`.
- So `tx`, the lag checker's reference, the monitor's and the test port's (TX2, not swapped), is what the
  flip-flops receive, and the loopback locks in normal polarity.
- The user's `txpol`/`rxpol` bits (`tx --txpol`) keep their meaning, 0 = as written, and are separate from the
  board's inversion.
- `datapath_info` [16]/[17] read the board inversion.

**The eye scan** (`firmware/eyescan.c`, the coordinator's brief):
0. **the burst is kept off the jacks** (the coordinator, 2026-11-25): before anything transmits, the firmware reads
   BAND and both attenuators, writes ATTEN_A = ATTEN_B = 127 (31.75 dB) and BAND = 0x0000 (row A, 10-350 MHz, on
   both channels) and waits for BAND_DRIVEN; after TX is off again it writes back the saved attenuation and band.
   A scan that would switch TX on itself refuses to run if the pMCU does not answer (`ST_I2C_NAK`); the reply's
   `found` bit 2 says the guard was not set (a scan with TX left to the caller);
1. RX_SEL low: each RX mux takes its flip-flop's 20 ohm output tap;
2. both lanes play PRBS-31 (TX_EN and the pMCU's CONTROL[0] on for the scan if asked: the flip-flops pass nothing
   otherwise, INTERFACES_POD.md 3.4);
3. for each delay step: set it (about 0.7 ms over I2C), wait `settle_us` (default 2 ms: TN-02206 Table 8.3 detects a loss of lock within
   500 us; a lost TX PLL lock is waited out, up to 50 ms), re-search both lag checkers, count for `dwell_us`
   (default 5 ms: 25 Mbit a lane);
4. a step is clean on a lane when its checker locked and counted bits with no error; **the delay is set to the
   middle of the widest run of steps clean on both lanes** (one delay serves both flip-flops); both lanes' windows
   and lags are reported (a lag that moves by one bit between two clean windows is the flip-flop taking the
   neighbouring bit: proof the scan crossed real eye edges).

**P23 (Jason, 2026-11-25): nothing transmits at power-up.**
- The eye scan runs only on command:
  - `EYESCAN` over UDP;
  - the host tool's `eyescan --apply --enable-tx [--csv F]`;
  - the MAVLink pre-takeoff check (`docs/MAVLINK.md` 3).
- **The scan:** steps 480-543 by 1 (640 ps, three 200 ps eyes), on row A with both attenuators at 31.75 dB (step 0
  above). It transmits PRBS for about 0.65 s (the I2C sets add about 45 ms), and about 1.2 s once the lag checker
  is shared.
- **Before the scan,** the delay word stays at `delay_default`.
- **CFG_SET refuses a config that would transmit at boot** (`boot_eyescan` or `boot_txen` set, or a `boot_start_mode`
  other than 0xFF).
- **Tests:** the PC model's eyes (`test_eyescan_centres_both_lanes`); the guard (`test_eyescan_keeps_burst_off_the_jacks`:
  the pMCU's enable never rises unless row A and full attenuation are set, and the band and attenuation come back).
- **The delay word's tests** run on the PC model's TCA6416A and MC100EP196B (`firmware/sim/hw_sim.c`). The eye
  follows the word the chip really applies: the latched word once the ports are outputs and LEN has latched it,
  D = 0 while they are inputs.
  - `test_delay_enable_rules`: off reads back 0; no eye scan while off; on at 505.
  - `test_delay_expander_order`:
    - the configuration is 0xFF before `DELAY enable=1` and after `enable=0`;
    - an enable writes exactly 0x02, 0x03, 0x06, 0x07, then 0x03 with LEN high;
    - a set writes 0x02, 0x03 (LEN low), 0x03 (LEN high) and never the configuration; 511 -> 512 applies only 511
      and 512;
    - after the expander's own power-on reset, an enable drives no port with its power-up 1;
    - no LEN edge ever races a D bit, and nothing reaches 0x20 with a 2-byte sub-address.
  - Breaking the order in `delay.c` (configuration first, LEN raised with D8/D9, or a set's 0x03 before its 0x02)
    fails the test.

## 9. Telemetry: the clock meters and TRIG OUT

Prompt 40 (`../docs/TELEMETRY.md` items 1, 8 and 10).

**The clock meters** (`cores/clkmon.py`) count every clock the FPGA sees and latch the count two ways:
- every 1 s of sys (62,500,000 cycles of the PLL from CLK25): **Hz against CLK25**;
- at every edge of the selected PPS (`pps_sel`: GPSDO or ZED-F9P): **Hz against GPS**, and the running count at
  that edge.

Each PPS also gets its interval in sys cycles (CLK25 against that PPS). Its interval in 2 ns ticks of the DCU clock
was already in the PPS registers (section 6).

| meter | clock | kind | counts |
|---|---|---|---|
| `clk25` | CLK25 (through the sys PLL, x 5/2) | the sys counter | sys cycles |
| `dp` | the DCU's TX clock / 2 (125 MHz at 5 Gb/s) | gray counter in `dp` | edges |
| `p2c` | P2C_CLK (LMK1D1204 OUT1, 312.5 MHz); in `5gpll` the fabric PLL's 250 MHz | 4-bit prescaler off the global network | edges / 16 |
| `ref_mon` | REF_MON, the GPSDO's reference: 125 MHz in flight (the drone's LBE-1421, 2026-12-01; `soc.py` constrains it at 125 MHz), 10 MHz in the lab. From netlist rp17 REF IN's bypass node (no squarer; the LTC6957-1's OUT2 before), LVDS | gray counter in its own domain | edges |
| `rx0`, `rx1` (not built since 2026-12-24: at most eight globals) | DCU0's recovered clocks, 250 MHz (45F) | prescaler on a global (a DCU clock output has no local route to the fabric: nextpnr fails to route it) | edges / 16 |
| `mon_rx` (not built since 2026-12-24) | DCU1 ch0's recovered clock (the monitor sampler), 45F only | prescaler on a global | edges / 16 |
| `eth_rx` | RGMII RXC, 125 MHz | gray counter in `eth_rx` | edges |

- **The 25F is at its LUT limit:** 101 % with all eight meters, 98 % with four. It builds `clk25` and `dp` only,
  no IMU stamps (BUCK5_PG only) and no TRIG OUT pin (`meters="light"`).
- **Present:** a meter that counted about 1000 or more in the last gate; a PPS with an edge in the last 1.5 s.
- **Resolution:** the PPS reaches sys through a synchroniser, so each PPS gate has +-1 sys cycle (16 ns) of jitter.
  - A single second of REF_MON reads to +-1 count. At 125 MHz one count is 8 ppb, and the gate's 16 ns is 2 counts
    more, so about +-24 ppb; at a lab 10 MHz, 100 ppb.
  - The firmware keeps REF_MON's running count at each of the last 17 PPS edges (`firmware/clocks.c`, polled from
    the main loop) and reports the ppb over the longest unbroken run: about 24 / 16 = 1.5 ppb at 125 MHz, 100 / 16 =
    6 ppb at 10 MHz. Its nominal is whichever of 125 and 10 MHz the count is nearer (`ref_mon_nominal()`).
  - The DCU clock against the F9P's TIMEPULSE reads to 2 ns a second (2 ppb) from the PPS interval registers.
- **Reported:**
  - STATUS: every clock's Hz against CLK25 and against PPS, the present and built bits, REF_MON's ppb and CLK25's ppb
    against PPS;
  - `CLOCKS`: the full table (counts, scale, nominal, Hz, ppb); `dctx_ecp5.py clocks` prints it.
- **Simulation** (`sim/run_clkmon.py`): four clocks, one of each kind of meter. Every gate and PPS count is within
  one count of the exact ratio, the present bits are right, and so is the PPS interval in sys cycles.

**TRIG OUT** (`cores/trigout.py`): a register-selected source, driven from a `dp` register so its edges keep a fixed
relation to the pattern's words.
- Sources:
  - 0: a manual level;
  - 1: the start: the dp cycle of a start's first word (the player's latency taken out);
  - 2: the GPSDO PPS: its detection cycle, a fixed 32 ns after the edge;
  - 3: the eye scan: high during each step's count, so a scope sees every step of the sweep;
  - 4 and 5: lane 0's and lane 1's pattern period. These use the player's new `period` pulse, which fires once a
    period at any start phase; the old `wrap` marker fires only when bit 0 lands on a word boundary;
  - 6: the monitor accumulating;
  - 7: the F9P's TIMEPULSE.
- Pulsed sources are stretched to `width` cycles of 8 ns; `invert` flips the output. `dctx_ecp5.py trig pps --width 125`.
- **Simulation:** the pulse width, the 3-cycle latency from a PPS, the level and its inversion, and the start pulse
  delayed by the player's 8 cycles.

**The Brain-1 side** (`brain1_patch/brain1_s4_s5.patch`, for `~/pcbs/DroneChirp-TXR/gateware`; apply with
`patch -p1`; the coordinator applies it).
- **What it adds:** `rtl/refmon_trig.v`.
  - REF_MON on S4 (P2, not clock-capable) is sampled in FCLK0 and counted against the FREQ gate (`FREQ_REFMON`,
    0x038) and between PPS edges (`PPS_REFMON` 0x330, `PPS_REFMON_TOTAL` 0x334), with STATUS[10] for present.
    Written for 10 MHz: FCLK0 is 125 MHz, so it cannot count the flight's 125 MHz reference (the pod's
    gateware/README.md, S4).
  - TRIG OUT on S5 (R4) runs from lane 0's TX clock (`TRIG_CTRL` 0x034): a level, the pattern start, the PPS, or
    the eye search.
  - Version 2. Also `dctx.py info` and `trig`, the README's tables, and the pin constraints.
- **Tested:**
  - `tb/tb_refmon_trig.v` passes, and with it all four pod testbenches. They were run in a copy with DroneChirp-TXR's
    `sim/` and `build/` linked read-only, because `tb/gen_mem.py` reads its patterns there.
  - `sw/test_sw.py`: 33 of 33.
  - **Vivado 2024.1** (a scratch copy, `tcl/build.sh`): **WNS +0.295 ns, WHS +0.020 ns**, 4,110 LUTs (+157) and
    7,738 registers (+294), bitstream written.

**Pins** (the board's plan, 2026-11-26 02:02): REF_MON_P/N on L20/M20 (PCLKT3_1/PCLKC3_1, LVDS, the board
terminates it; on H2/G1, bank 6, until the bank-3 replan), TRIG_OUT on A2 (to a 74LVC2G17 pair and the MMCX),
MON_SEL on P20 (gone on 2026-11-27: U107's P16 now, section 18). The board's slow inputs
(`cores/boardin.py`): **IMU_INT1/2** (A3/A4, the LSM6DSO's interrupts) are time-stamped on the 8 ns PPS timebase
with an edge count each, and **BUCK5_PG** (M18: the drone's 5 V buck in regulation; low on USB power) is a level;
all in STATUS. `pinmap.py` still gives a provisional free ball to any of these a plan lacks (`OPTIONAL_TELEMETRY`),
and the build report lists it; with the board's current plan none is provisional.

## 10. The in-flight monitor

> **The default 45F build since Prompts 41-42 has DCU1 and the snapshots, not the correlator.** The coordinator
> approved this so the GNSS recorder fits (`RECORDER_PLAN.md` section 1).
> - DCU1's stream goes into capture lane 1 (`CAP_START` source bit 1) in bursts. Trigger 3, with a target on a
>   pattern period start, aligns each burst.
> - The bursts are recorded, and the line-by-line correlation below runs on the ground with `tools/monlib.py`.
> - The correlator described in this section is built, simulated and tested, and stays available as
>   `DroneChirpSoC(with_correlator=True)`, for a larger device or a build without the recorder.

`../docs/TELEMETRY.md` item 10. A fifth NB7V52M samples the transmitted, filtered signal to one bit at 5 GS/s, from
either channel's post-filter tap (through the SPDT switch, `MON_SEL`), into **DCU1 ch0 RX**.
- DCU1 runs from LMK1D1204 OUT3 on REFCLKP/N_D1 (EXTREF1), at the same x16.
- Its FIFOs are clocked from DCU0's TX clock, so the monitor stream arrives in `dp` like the GNSS lanes. This is the
  same frequency-locked argument as DCU0's RX: one LMX2572 behind both.
- DCU1 ch0 TX (the test port) idles, or mirrors either lane (`dcu1tx lane0`).
- The 45F only: the 25F has one DCU.

**The method: synchronous averaging, then a DFT on the host** (`cores/monitor.py`):
1. A pattern of N bits repeats every P = N / 40 words, and every line of its spectrum sits on a multiple of fs / N.
2. A **retunable DDC** takes the stream to complex baseband at fs / 400 (12.5 MS/s): L = P / 10 samples a period.
   - It has the GNSS DDC's structure, but its 40 window ROMs are LUT RAM, so the host loads any centre f_c.
   - The NCO and the decimator restart at every period start, counted from a wrap of the selected lane. Every period
     is therefore processed identically.
3. **An accumulator per sample** (L up to 1024, 36 bits, I and Q) sums M periods.
   - The first period after the start is skipped, because the window and the CIC still hold earlier samples.
4. **The host's L-point DFT of the record gives every line within the DDC's band at once:** 1024 lines (64 for
   CHORD_5g), 12.5 MHz wide, at f_c + m fs / N.
5. **The reference:** the same run on the lane's TX words (`--source tx0`) goes through the identical processing.
   The ratio, line by line, is the analog path's transfer function: rows, switches, stubs and sampler, with the DDC's
   own response cancelled.
   - **The board's pair twists (rp8, 2026-11-26)** are in that path:
     - **RX2** (the sampler's output into DCU1 CH0) is P/N-swapped after C1423/C1424. The gateware negates the
       stream where it enters the monitor path (`cores/monitor.py` SamplerInput), so the snapshots and the
       correlator see true polarity, and the ratio's sign is right.
     - **CLK_SM** (the sampler's 5 GHz clock) is inverted at C1421/C1422. The sampler therefore samples half a
       period, 100 ps, away from the TX flip-flops' edges.
   - **What CLK_SM's 100 ps does:** a fixed delay of 100 ps (modulo one bit, which the correlation's whole-bit lag
     absorbs). In the ratio it is a linear phase, -2 pi f x 100 ps: 18 degrees at 500 MHz, 36 at 1 GHz, 54 at
     1.5 GHz.
   - **Nothing in the gateware or the host assumes an absolute phase**, so no logic changes:
     - the ratio is taken against the lane's own TX words;
     - the in-flight use is drift, which a static offset cancels;
     - `tools/monlib.py` has no phase expectation (the PC model's 1200-bit delay is a model of the PC only).
   - **An absolute reading of the ratio's phase**, e.g. against a model of the rows, must subtract
     2 pi f x 100 ps, or calibrate it once on the bench.
6. Retuning walks the band (`monitor --sweep 300 1500 10`).

Details:
- **Time per slice:** M = 64 periods of CHORD_5g take 0.33 ms, and the readout over UDP takes a few ms.
- **f_c** is snapped to the grid where the NCO turns a whole number of times a period (976.6 kHz for CHORD_5g).
- **N** must be a multiple of 400 bits: every 5 Gb/s pattern in DroneChirp-TXR's sets is.
- **Checks itself:**
  - `misaligned`: the lane wrapped with the period counter not at 0, i.e. a wrong P;
  - `saturated`: a sample hit 20 bits; lower `shift`.
- `dctx_ecp5.py monitor --fc 800 --periods 64 --ref tx0 --csv lines.csv --plot lines.png` prints the strongest lines
  and their ratios, writes every line to the CSV and plots amplitude, ratio and phase.

**Cost** (45F, `docs/BUILDS.md`): one DDC (4 multipliers, a single cos table read on two ports: 1 block RAM), 40 LUT-RAM
ROMs, 4 block RAMs of accumulators, DCU1 and its gearbox.

**Simulation** (`sim/run_monitor.py`, the coordinator's brief):
- **The test signal:** a pattern of five tones on the line grid (N = 25,600 bits, as CHORD_5g), one bit, goes
  through a **modelled filter**:
  - a resonator, Q 30, 1.3 MHz off the centre: 5.8 dB and 134 degrees across the window;
  - a 37-bit delay.
- **Then the sampler:** noise (1.5 times the signal's rms) and a **one-bit quantiser**, with new noise every period.
- **Checks:**
  1. **Bit for bit:** the RTL's 64 complex accumulators equal `tools/monlib.py`'s independent model after 16
     periods. This holds for the monitor stream and for the TX reference, after all 640 ROM entries are loaded
     through the write port.
  2. **The filter comes back:** on every strong line, amplitude within 0.37 dB and phase within 2.2 degrees of the
     model filter, after one common complex factor (the quantiser's gain).
  3. **Bookkeeping:** `done` after M + 2 periods; `misaligned` set by a period register 10 words short.
- **Host test:** the PC model's monitor path is 1200 bits of delay at half amplitude. The host test recovers it from
  CHORD_5g's lines to 0.01 dB and 0.1 degree.

## 11. The SoC, its builds, timing and utilisation

`soc.py`: VexRiscv "lite" (rv32im, instruction cache) at 62.5 MHz; a 48 kB BIOS ROM on the 45F (the "lite" console;
32 kB without a console on the 25F), 8 kB SRAM; the W9825G6KH through LiteDRAM's GENSDRPHY with a 2 kB L2 and the
BIOS's clock-phase leveling (the tutorial's stepper, 64 steps of 0.25 ns); LiteEth on the RTL8211F (the tutorial's
RGMII PHY with its preamble fix), with **Etherbone and the CPU's MAC on one PHY** (LiteX's hybrid interface: two MACs
and two IPs, both set from the flash config); LiteSPI (quad reads, a master for writes); a bit-banged I2C master to
the pMCU and the delay word's TCA6416A (open drain, clock stretching); the pod's S lines, PMCU_NRST (open drain,
OPENDRAIN=ON), PMCU_BOOT0, PWR_ST; WDT_KICK's kicker (section 19); the DCU0 refclk input EXTREF0 with its 100 ohm termination and internal DC bias on (the board AC-couples it:
its INTERFACES.md 6, TN-02077 6); the clock meters, TRIG OUT and the board inputs (section 9); both DCU0 channels;
on the 45F DCU1 (EXTREF1, the monitor sampler, section 10); the datapath, capture and the GNSS DDC (one, switchable
between the lanes, on the 45F; none on the 25F); the recorder's pins held safe (section 15).

Timing and utilisation of every build (`docs/BUILDS.md`, generated from `build/*/report.json`; nextpnr-ecp5
0.11.1-83, speed grade -8, the passing seed with the most margin kept).

(**Rebuilt 2026-11-27 08:09** without ALERT_N and MON_SEL, section 18: timing met, dp 131.2 MHz, sys 73.9; the
paragraph below is the build before it.)

**The 45F build of 2026-11-26 17:29** (the current one is 2026-12-01 20:45: section 19, `docs/BUILDS.md`): the delay word over I2C, the SDRAM swap, the bank-3 replan, the
registered mode-3 compare, the rp8 polarity and the lag checker's FSM in `dp`.
- **Timing met on 2 of 4 seeds** (router1, 1 thread each): seed 3 kept, dp 133.9 MHz, sys 73.7; seed 1 dp 133.5,
  sys 73.0. Seeds 2 and 4 were still routing at the 150-minute limit.
- **dp's margin** is 7.1 %, against 1.9 % before the compare was registered (seed 7 of the 08:03 build, dp
  127.3 MHz). The pre-swap pins gave 137.9.
- **The history:** section 17 has every run; the build before the pin changes is
  `build/history/45F_5g_delay_on_fpga_pins.json`.

| | 45F_5g |
|---|---|
| device | LFE5UM5G-45F-8BG381I (the industrial grade; the tools know it as the 8BG381C) |
| line rate | 5 Gb/s = 312.5 MHz x16 |
| pin plan | ../build/fpga_pins.json |
| verdict | **PASS**, seed 3 (2 of 4 seeds pass) |
| DCU recovered clock (meter, DCCA) | 869.6 MHz (needs 250.00) PASS |
| DCU recovered clock (meter, DCCA) | 875.7 MHz (needs 250.00) PASS |
| DCU recovered clock (meter, DCCA) | 892.1 MHz (needs 250.00) PASS |
| REF_MON (10 MHz) | 460.6 MHz (needs 10.00) PASS |
| P2C_CLK meter (local, 4-bit counter) | 737.5 MHz (needs 312.50) PASS |
| dp (datapath, 40-bit words) | 133.8 MHz (needs 125.00) PASS |
| RGMII RXC | 242.1 MHz (needs 125.00) PASS |
| RGMII TX (eth_ref) | 192.8 MHz (needs 125.00) PASS |
| dp_full (DCU TX clock, gearboxes) | 344.6 MHz (needs 250.00) PASS |
| sys (CPU, bus, SDRAM) | 73.7 MHz (needs 62.50) PASS |
| global clocks | 10 of 16 |
| dp/dp_full crossings (limit 2.0 ns) | 1.25, 1.00 ns |
| LUT4 | 33654 / 43848 (77 %) |
| FF | 19716 / 43848 (45 %) |
| LUT RAM (RAMW) | 668 / 5481 (12 %) |
| block RAM (DP16KD) | 96 / 108 (89 %) |
| multipliers | 8 / 72 (11 %) |
| I/O | 116 / 245 (47 %) |
| BIOS | 42292 of 49152 bytes |
| built | 2026-11-26 17:29, 229.6 min |
| features | dcu1 snapshots, ddc, recorder pins held, etherbone, trig_out; meters clk25 dp p2c ref_mon rx0 rx1 mon_rx eth_rx |

**The board is 45F only** (the coordinator, 2026-11-25).

- **The 25F variant is retired.** Its last build (the light telemetry set: CLK25 and dp meters, no TRIG OUT or IMU stamps, no Etherbone, no DDC) met timing on the 2 seeds that finished: dp 130.6 MHz, sys 76.5 MHz, 23,135 LUT4 (95.3 %), 52 of 56 block RAMs. The other 6 seeds were stopped while still routing. With all eight meters it needed 101 % of its LUT4s (build/history/25F_5g_light_retired.json).
- **The 3.75 Gb/s and fabric-PLL variants** were not rebuilt after Prompt 40. The last 3.75 Gb/s build (real pins, two DDCs, 2026-11-25) met timing on 8 of 8 seeds (build/history/45F_3g75_real_pins_ddc.json).
- **The recorder's bitstreams** (RECORDER_PLAN.md):
  - the default: L1/E1 on both lanes, with Etherbone;
  - **B1I: a separate bitstream without Etherbone**, at an estimated 81 %;
  - neither is built yet.

Tools: Yosys 0.70+240 (git sha1 5cdfd1241, Release, Clang /usr/bin/clang++ 21.1.8); "nextpnr-ecp5" -- Next Generation Place and Route (Version nextpnr-0.11.1-83-g9691ce8c).

The 25F (24,288 LUT4, 56 block RAMs) holds the design without Etherbone and the DDCs, with 4,096-word pattern RAMs
(163,759 bits) and 1,024-word capture FIFOs; the firmware's UDP server still runs (on the CPU's MAC).

## 12. Register map

`docs/REGISTERS.md` is generated from the SoC's CSR objects and a build's `csr.json`: every register of the DCU,
datapath, capture, DDC, pod, meter, Etherbone-address and I2C blocks, with its address and fields. The delay word has
no registers since 2026-11-25: it is an I2C write to U107 (section 8). The same
addresses serve the CPU (the generated `csr.h`) and the host (Etherbone, or the UDP server's REG_READ/REG_WRITE).
The datapath's status is a **snapshot**: write `datapath_snap_request`, wait for `datapath_snap_seq` to change, then
read a coherent, static set (every value from one `dp` cycle). Every other crossing is explicit in
`cores/datapath.py`: quasi-static controls through MultiReg (set them, then start), pulses through
PulseSynchronizer.

## 13. The UDP protocol, the firmware and the host tool

**The protocol** (`tools/proto.py`, the one definition; `firmware/proto.h` is generated from it): UDP to port 7000;
request `0xDC, 1, cmd, flags, u32 seq, payload`; reply `0xDC, 1, cmd | 0x80, flags, u32 seq, u8 status, 3 x 0,
payload`; little-endian. A repeated `seq` is answered from the firmware's reply cache without acting again, so the
host's retries never double a write.

| Command | Does | dctx.py's equivalent |
|---|---|---|
| `INFO`, `STATUS` | identity, line rate, RAM depth, addresses; DCU, TX_EN, RX_SEL, the pMCU's alert (polled, section 18), delay, lanes, loopback, capture; every clock in Hz against CLK25 and against PPS, REF_MON's and CLK25's ppb; DCU1; BUCK5_PG and the IMU's interrupt stamps; the pMCU's power block (0x4100, cached once a second) | `info` |
| `CLOCKS` | the clock meters' full table, and which PPS gates them (section 9) | |
| `TRIG` | TRIG OUT's source, inversion, level and width (section 9) | |
| `PMCU_RESET`, `ALERT_USB` | a PMCU_NRST pulse, with the delay chip held off until the PLL relocks (BUSY, and no pulse, while the pMCU's BOOT_OPT says WAITING); CONTROL[10] (ALERT_LATCH takes the USB heater limit), optionally saved | `alert-usb` |
| `WDT` | WDT_KICK's kicker status; the pMCU's WDT_EN (CONTROL[13]) armed or disarmed now, or stored (CAL_WDT_ARM, CAL_SAVE); STOP (the watchdog test) | `wdt` |
| `FLASH` | the flash map and the golden region's block protection (SR1-SR3, the state found at boot, the status-register writes made); set it again | `flash` |
| `RECOVER`, `PMCU_IMAGE` | the pMCU's ROM bootloader (section 19, `docs/RECOVERY.md`): probe, enter (BOOT_KEY or the pin), exit, read, write, erase, flash an image (staged over UDP, or the flash's `pmcu` or `golden_pmcu` copy) | `pmcu-boot`, `pmcu-flash`, `pmcu-image` |
| `ALERT` | the pMCU's alerts from the 10 Hz poll of STATUS and ALERT_LATCH (section 18): the bits collected, how many began, active, seen; `clear` | `alert` |
| `MON_SEL`, `DCU1_TX` | the monitor's RF switch (0 channel A, 1 channel B: U107's P16; `applied` reads the pin back); DCU1 ch0 TX (the test port): zeros or either lane, electrical idle | `monsel` |
| `MEMCHECK` | the block RAMs read on the DCU's clock against what they should hold; `repair` writes what is wrong again (section 20) | `memcheck` |
| `MON_START`, `MON_STATUS`, `MON_READ` | the in-fabric correlator (built only with `with_correlator`; section 10): window coefficients, NCO step, period, M; its record | `monitor` |
| `PAT_BEGIN`, `PAT_DATA`, `PAT_COMMIT` | load a pattern (bytes LSB first, CRC-32 checked), pack, write, read back; optionally save to a flash slot | `pattern load` |
| `PAT_FLASH`, `PAT_SLOTS`, `PHASE`, `LANE` | a pattern from a flash slot; list slots; the start phase; source (pattern, PRBS-7/15/31, fixed, zeros) and polarities | `pattern prbs`, `tx --txpol/--rxpol` |
| `START`, `STOP` | both lanes: now, next GPSDO PPS, next F9P TIMEPULSE, at a count | `start` |
| `TXEN` | TX_EN (with the DCU interlock, or forced), and the pMCU's output enable | `txen on|off [--force] [--pod]` |
| `POD_READ`, `POD_WRITE`, `BAND` | the pMCU's registers (0x4000 + offset, 32-byte transfers); a band change, waiting for BAND_DRIVEN | `pod`, `band` |
| `LOOPBACK`, `PPS` | the lag checkers' counts (clear, relock); both PPS inputs' records | `loopback`, `pps` |
| `DELAY`, `EYESCAN` | the delay word and the chip's enable (over I2C to U107; `applied` is the word on its pins); the eye scan (up to 80 steps a call) | `eye_search.py` |
| `RXSEL` | RX_SEL and GNSS_EN (the LNAs first), re-acquiring the receivers | (GATEWARE.md 1.1) |
| `CAP_START`, `CAP_STATUS`, `CAP_READ`, `DDC` | GNSS capture (raw or DDC), its status, the readout stream; the DDC's NCO and shift. `source` bit 1: lane 1 takes the monitor sampler (DCU1), the in-flight monitor's snapshots | |
| `CFG_GET`, `CFG_SET`, `CFG_SAVE` | the flash config: IP, netmask, gateway, MACs, the Etherbone IP, the UDP port, the pMCU address, the power-up actions | |
| `REG_READ`, `REG_WRITE`, `DCU`, `REBOOT` | raw bus access; DCU restart and SCI register access | `rd`, `wr`, `drp` |

**The firmware** (`firmware/`): at power-up the flash config (or the defaults: DHCP, then 192.168.10.50; Etherbone 192.168.10.150,
pMCU 0x31); the network (static addresses); the S lines low; the delay chip held off (U107's ports inputs) until
the pMCU's PLL locks, then the default word over I2C; the boot patterns from flash slots; the eye scan; then, if configured, TX_EN and a start;
then the command server forever. `firmware/sim/` compiles the same command server, pattern loader, eye scan, pMCU
code, delay-word code (`delay.c`) and config for a PC on a model of the board (`hw_sim.c`, with a TCA6416A at 0x20)
and answers UDP on 127.0.0.1.

**Not simulated** (CLAUDE_PCB.md section 9: give each a bench check on day one): `hw_soc.c` (the CSR layer, and
libbase's I2C with a 1-byte command and a repeated start against the real TCA6416A; its raw I2C frames against the
pMCU's ROM bootloader; its LiteSPI master sequences for the flash's status registers),
`main.c`'s start-up, libliteeth's UDP on the real MAC, liblitespi's erase and program (a config written and read back
across a fresh power-up), and the BIOS's flash boot.

**The host tool** (`tools/dctx_ecp5.py`; `-H` host, `-P` port): the commands in the docstring and above. Its tests
(`tools/test_dctx_ecp5.py`, 51; the 12 of section 19 among them) are unit tests of the packing, the protocol and the telemetry decoding, and runs of
the real tool against the simulated device: pattern loads (the C's RAM words equal Python's, word for word),
bad CRC, too long, flash slots, start, bands (waits for BAND_DRIVEN), TX_EN with the pMCU, telemetry, a repeated
request acted on once, the eye scan on both lanes and one, the delay enable rules and the expander's write order
(section 8), capture round trip, config across a reboot, loopback and PPS, the clocks, P23 and P24, TRIG OUT, the
monitor, the pMCU reset.

## 14. What was verified, what was not, and what to check first

| | |
|---|---|
| Verified in simulation | the player's bit order, lengths, start phases, markers; the gearboxes' bit order at both CLKDIVF phases; the PPS start of both lanes in one cycle, PPS stamps, phase registers, glitch rejection; the lag checker's lock, counts, inversion and its refusal of a muted loop; the capture's SDRAM image at every decimation and its overflow; the DDC bit for bit and in frequency; the firmware's command server, packing, eye-scan logic, capture readout and config, with the real host tool |
| Verified by the builds | the DCU's 104 parameters in the bitstream; timing at -8 in every domain; 7 global clocks (2026-12-25; at most 8); the gearbox crossings under 2 ns; the pin plan's rules |
| **Not verified at all** | anything on hardware: the TX PLL at 312.5 MHz x16, the DCU's eye at 5 Gb/s, the RX FIFO read on the TX clock, the IDDRX1F PPS sampler's bit order, the RGMII timing with both delays in the PHY, the SDRAM at 62.5 MHz, the delay chip's LEN polarity, the TCA6416A's register pairs and repeated-start read, the
pMCU's I2C protocol, the BIOS's flash boot, the firmware's CSR layer |

**First things to check on a board, in order** (each one alone, CLAUDE_PCB.md section 33):
1. the serial console and the BIOS banner (the global clocks are 7, at most 8: section 33's failure would show here);
2. `dctx_ecp5.py info`: the DCU's TX ready and `dp` at 125.000000 MHz (= refclk x 16 / 40: the refclk and the PLL
   work), the P2C_CLK meter at 312.5 MHz / 16;
3. the pMCU's ID over I2C (`pod`), then its PLL lock, then the delay chip enabled: U107 answers at 0x20 and
   `delay` reads back the word on its pins (the boot message names it); `flash` (the golden region's protection set,
   QE 1) and `wdt` (WDT_KICK toggling on leases; `docs/RECOVERY.md` 3 arms the watchdog);
4. `pattern prbs`, `rxsel loopback`, `txen on --pod`, `loopback -t 10` (both lanes lock, count, no errors);
5. `eyescan --apply`, then the windows at 3.75 Gb/s if 5 Gb/s shows none; `memcheck` after some hundred `dcu restart`s
   (section 20), and the lanes' places (`../docs/BRINGUP.md` section 3a);
6. `pps -n 5` with a GPSDO; `start --at pps` and TP0 (the pattern marker) on a scope against the PPS;
7. `rxsel gnss` and a capture through the DDC, into GNSS-SDR on the ground.

## 15. The pin plan

`pinmap.py` builds from **the board's `../build/fpga_pins.json`** (first 12:32, 2026-11-25; now 02:02, 2026-11-26;
`docs/INTERFACES.md` 1). Before that the provisional plan (real balls on both the 45F and the 25F) was used. It is
kept in `build/history/pins_provisional_original_2026-11-25.json`; `pins_provisional.json` is now a copy of the
board's plan, so neither pin file in gateware/ disagrees with the board. A plan whose names differ
fails with the list of missing nets (rename them in `NETS`: the board's names win). `pinmap.check()` refuses a plan
that breaks a rule the gateware relies on, and the builds run it:
- clock inputs on PCLK pins: CLK25, ETH_RXC, P2C_CLK_P, REF_MON_P (and P2C_CLK and REF_MON each on a
  true/complement pair of a left or right bank, where LVDS inputs exist: TN-02032 4.11.6);
- the PPS inputs (PPS_GPSDO, PPS_F9P, PPS_F9P_B) on clock-capable balls (GR_PCLK or PCLK), as the board plans them
  (2026-11-26). The gateware samples them as data in an IDDRX1F, but a counter could take one as a clock;
- nothing but the flash in bank 8 (bank 8 also has no output DDR registers: ECP5-2ADC-2DAC REVB 1), and WDT_KICK on
  V1 (D4/IO4, a parallel-configuration data bit, unused in master SPI with one flash: `pinmap.BANK8_OK`);
- no ball that only the 45F has (A15, C9, D10, E10, M5, T16);
- the SerDes nets on the DCU's own balls.

**What the real plan and the board's INTERFACES.md 6 changed** (adopted 13:40-14:10): the names CLK25, P2C_CLK_P/N,
PMCU_SCL/SDA; the REFCLK input's DC bias on; TX_EN low until a lane plays data; DLY_FTUNE (a PWM),
PMCU_NRST (open drain), PWR_ST; no user button (the PLL's reset is now internal only); the test points on SPARE3_0/1
(the board's test pads); no FPGA delay on RGMII RX (both delays are strapped in the PHY); no on-chip termination on
P2C_CLK (the board's 2 x 49.9 ohm); the DLY_* lines held low until the pMCU's PLL locks (the DLY_* lines have since
left the FPGA: below). The board agent says phase 2 may permute buses within their banks: rerun `build.py` after it,
nothing else changes.

**Later additions to the plan (2026-11-25):**
- **Telemetry:** REF_MON_P/N H2/G1, TRIG_OUT A2, MON_SEL P1, IMU_INT1/2 A3/A4, BUCK5_PG M18 (section 9).
- **DCU1:** RX2/TX2 (Y14/Y15, W13/W14) and REFCLK1 (Y19/W20, EXTREF1, with the same 100 ohm and DC bias as EXTREF0).
- **The recorder's pins** (final; `RECORDER_PLAN.md` 9):
  - the microSD: SD_CLK A5, SD_CMD B1, SD_D0-3 B2-B5, SD_CD_N C1, SD_PWR_EN C2;
  - the eMMC (not fitted; its place only): CLK D2, CMD D3, D0-7 D5/E1/E3/E4/E5/F4/F5/G5, RST_N H3;
  - the two F9Ps' I2C buses (A: K5/J1, READY E2; B: J5/H1, READY F2) and the second TIMEPULSE (PPS_F9P_B, H4);
  - the Cube's TELEM2 (RX C3, TX C4, CTS C5, RTS D1);
  - **held safe until the recorder is built:** the card unpowered with its lines Hi-Z and no pull; the eMMC's clock
    low and its lines Hi-Z; both I2C buses released; TELEM TX idle high and RTS low; the levels in
    `recpins_status`.
- **The delay word left the FPGA** (19:05; section 8): the MC100EP196B is driven by the TCA6416A U107 at 0x20 on
  PMCU_SCL/SDA. `NETS`, the platform's `delay` resource and the `Delay196` core are gone.
  - The 14 bank-6 balls it had are free: P2, P3, P4, P5 (D0-D3), N1-N5 (D4-D8), M1 (D9), M3 (LEN), M4 (SETMIN),
    L1 (SETMAX), L2 (FTUNE). The recorder may use them (`RECORDER_PLAN.md` 9).
  - The plan has 153 signals; no other ball moved.
- **The SDRAM ball swap** (the routing agent, approved; landed 20:31):
  - the same 39 balls, permuted within banks 0/1: DQ, DQM and A in bank 1, the control lines in bank 0;
  - CLK moves to D7 (PT9B, an ordinary bank-0 PIO: its ODDRX1F still fits);
  - old and new for every signal: `../build/sdram_swap.json`;
  - no other ball moved (checked against `../build/fpga_pins_before_swap.json`: 38 nets changed, all SDRAM_*);
  - `pinmap.py` takes the balls by net name, so nothing changed in the gateware. The 45F build was restarted on the
    new plan.
  - **The SDR PHY:** LiteDRAM's GENSDRPHY registers every SDRAM pad in its own I/O cell (OFS1P3BX outputs and DQ
    output enables, IFS1P3BX DQ inputs, ODDRX1F for CLK). After routing, all 39 pads have their registers in their
    own IOLOGIC (the seed's textcfg: OUTREG, TSREG and INREG FF, and CLK on D7 in IDDRX1_ODDRX1 mode). The
    ball-to-register timing is therefore the I/O cell's on any ball, and the fabric side is in `sys` (section 11).
    As before the swap, nextpnr has no constraints on the SDRAM's board-level I/O timing: the BIOS levels the
    clock's phase at every boot.
- **11 balls from bank 6 to bank 3** (the layout agent, by direction; 2026-11-26 02:02). All are LVCMOS33 at +3V3
  except REF_MON (LVDS); nothing else moved (checked against `../build/fpga_pins_before_replan.json`):

  | Net | Was | Now | Pad |
  |---|---|---|---|
  | ALERT_N | K1 | U18 | PR68A |
  | GNSS_EN | L5 | R20 | PR62B |
  | MON_SEL | P1 | P20 | PR62A |
  | PMCU_NRST | K4 | P19 | PR59C |
  | PMCU_SCL | K2 | U19 | PR65C |
  | PMCU_SDA | K3 | T19 | PR65A (the bus with the pMCU and U107) |
  | PPS_GPSDO | J4 | L18 | PR38C, GR_PCLK3_1 (was GR_PCLK6_0) |
  | REF_MON_P | H2 | L20 | PR35A, PCLKT3_1 |
  | REF_MON_N | G1 | M20 | PR35B, PCLKC3_1 (no port: LVDS on the P ball) |
  | RX_SEL | L4 | T20 | PR62C |
  | TX_EN | L3 | U20 | PR62D |

  - P2C_CLK (G2/F1), PPS_F9P (J3) and the F9P I2C pairs stay on bank 6.
  - Bank 3 is a right-side bank: its IOLOGIC has the IDDRX1F that samples PPS, and LVDS inputs for REF_MON.
  - `pinmap.check()` passes on the plan, with the new PPS rule.
  - The `OPTIONAL_TELEMETRY` fallbacks in `pinmap.py` now carry the board's own balls (unused while the plan has
    the nets).
  - The 11 balls vacated in bank 6 (K1, L5, P1, K4, K2, K3, J4, H2, G1, L4, L3) are free, as are the delay word's 14.
- **Check:** the generated LPF (132 ports) agrees ball for ball with the board's `dronechirp_ecp5.lpf` (120 ports,
  2026-11-26 02:02, after the SDRAM swap and the bank-3 replan).
  - The method (`tools/lpf_compare.py`, exit status 1 on anything unexpected): compare the `LOCATE COMP` balls, then
    check, ball by ball, that both LPFs' ports name the plan's net on that ball.
  - Result: 116 balls in common; 0 mismatches on either side.
  - Both now declare P2C_CLK and REF_MON as LVDS on the P ball only, with no port for the N ball.
  - The only differences: the 16 dedicated SerDes balls (the gateware locates them, the board's LPF leaves them out),
    and the board's FTDI_DTR_N/RTS_N and SPARE7_0/1 (G16, G18, F3, G3), which the gateware does not use.
  - **A fix on the board's side:** its LPF had made REF_MON_N an LVCMOS33 output, which would have driven against the
    LTC6957-1's OUT2- through C1426. The gateware never drove it: `dc_platform.py` declares `ref_mon` LVDS on the P
    ball only.

## 16. Risks and open questions

**Next: the GNSS recorder** (Prompts 41-42).
- It is designed but not built: `RECORDER_PLAN.md` has the design, the resource split and a 3-5 day estimate.
- The board has no companion computer, so the recorder is now the 45F's priority, ahead of the in-fabric correlator.

**Decided (2026-11-25, Jason and the coordinator; parity items P23-P24):**
1. **P23:** nothing transmits at power-up. The eye scan and any pattern start run only on command. Done in the
   firmware.
2. **P24:** DHCP first, then 192.168.10.50 after about 10 s (the pod: .51), settable and saved in flash
   (`config set dhcp=0|1 ip=...`, then `config save`). Done, with libliteeth's DHCP client. There is no lease
   renewal: the address is kept until a reboot.
3. **The 45F only:** the 25F light variant is retired (its notes are kept in `docs/BUILDS.md`).
4. **B1I:** a separate bitstream without Etherbone; the default build keeps Etherbone (`RECORDER_PLAN.md` 1).
5. **The pMCU's I2C address stays 0x31.**

**Still open:**
3. **The DDC's scope**: one retunable channel a lane, no FIR, 4-bit output, fits the 45F beside everything else.
   Three channels at once, the FIR and the 2-bit requantizer of GATEWARE.md need about twice the DDC's fabric; on
   the 45F that means dropping Etherbone (the UDP server does what it does) or the lag checkers in flight.
4. **The 25F** builds without Etherbone and the DDC, with 164 kbit patterns: is that the 25F wanted, or should the
   25F keep the DDC and lose something else?
5. **Two IP addresses** (the firmware's and Etherbone's) is how LiteX shares one PHY between the hardware UDP stack
   and the CPU; the defaults are .50 and .51.

**Open technical risks:** section 4's five; the IDDRX1F's sample order on the PPS inputs (a reversed order would make
the quarters wrong but every tag still constant: check with a known cable delay, as the pod's README section 9
item 3 says); the SDRAM's read window at 62.5 MHz (the BIOS levels the clock phase at every boot; the tutorial board
had 225 of 360 degrees at 50 MHz); the RGMII receive timing with both delays in the PHY (E.07 of the tutorial found
every FPGA delay 0-108 taps working on its board, so the window is wide).

## 17. The delay word over I2C (done, 2026-11-26)

**The change** (the board, 19:05): the MC100EP196B's control moved to a TCA6416A (U107) at **0x20 on the PMCU bus**,
the same bit-banged master as the pMCU at 0x31 (`docs/INTERFACES.md` 2). That freed the 14 bank-6 balls DLY_D0-9,
LEN, SETMIN, SETMAX and FTUNE. `build/fpga_pins.json` has 153 signals and `dronechirp_ecp5.lpf` 120 ports; no other
ball moved.

| Port | MC100EP196B | Note |
|---|---|---|
| P00-P07 | D0-D7 | |
| P10, P11 | D8, D9 | |
| P12 | LEN | high holds the word, low is transparent |
| P13 | SETMIN | 0 unless `DELAY setmin=1` |
| P14 | SETMAX | 0 unless `DELAY setmax=1` |
| P15 | FTUNE | DNP: kept 0 |
| P16 | MON_SEL | since 2026-11-27: the monitor's switch, 0 channel A, 1 channel B (section 18) |
| P17 | | spare: kept 0 |

**Done (gateware agent 2, 20:10-; `../CLAUDE_CODE_CHAT.md`, "Gateware agent (2)"):**
1. **Gateware:**
   - removed: the `delay.*` NETS (`pinmap.py`), the `delay` resource (`dc_platform.py`), `Delay196` and its `delay_*`
     CSRs (`soc.py`, deleted from `cores/podio.py`);
   - `tools/regmap.py` lists `i2c0` instead of `delay`;
   - `build.py --threads N` sets the threads per nextpnr run.
2. **The LPF:** it matches the board's ball for ball (`tools/lpf_compare.py`; section 15: 116 balls in common, 0
   mismatches).
3. **Firmware:**
   - `firmware/delay.c`, shared by the SoC and the PC model;
   - `hw_i2c_write1`/`hw_i2c_read1` in `hw_soc.c`, with a 1-byte command and a repeated-start read (the data
     sheet's 8.6.4.2);
   - the CSR code and the FTUNE PWM are gone;
   - the API is unchanged (`eyescan.c`, `cmd.c` and `pmcu.c` need no code change).
   - The sequences are in section 8. Two changes from the first plan:
     - **An enable raises LEN in a write of its own**, after the configuration. Raised in the first write (0x03 with
       LEN = 1 before the configuration), it would rise at the same ACK as D8 and D9 were first driven: a race
       against the chip's 200 ps setup time.
     - **A set writes 0x02 first**, while LEN still holds, then 0x03 with LEN low, then LEN high. It is the same two
       transfers, but the chip never applies a mixed word: with 0x03 first, 511 -> 512 would pass 767 for 90 us.
4. **The PC model:** a TCA6416A and an MC100EP196B in `firmware/sim/hw_sim.c`; the eye follows the word the chip
   applies.
5. **Tests:**
   - `test_delay_enable_rules`, the eye-scan tests and `test_pmcu_reset_and_alert` pass unchanged in their checks;
   - new: `test_delay_expander_order` (section 8);
   - `./run_tests.sh`: everything passes; the host tests are 37/37.
6. **Rebuild:** 45F_5g (section 11; `docs/BUILDS.md`, `docs/REGISTERS.md`).
   - **02:19-05:47 (2026-11-26), 8 seeds** on the plan after the SDRAM swap and the bank-3 replan: 2 at a time, 1
     thread each, pinned to CPUs 30-31, each stopped at 50 minutes (`build.py --seed-timeout 50`).
     - **No seed finished**: all 8 were still routing at the limit
       (`build/history/build_45F_5g_replan_8seeds_50min.log`).
     - The machine was oversubscribed (load about 40 on 32 cores), and the pin to two CPUs kept the runs from moving
       to idle cores: placement took 206-401 s of HeAP against 65 s for the same seed on the swap plan.
     - Seed 1 was converging (2,217 overused wires left).
     - Seeds 2-8 were congested (98k-146k left). The same happened to seeds 2 and 3 on the swap plan, which never
       converged in 5 hours. Before the swap, 8 of 8 seeds passed in 7-15 minutes.
   - **05:50-08:03: seeds 1 and 7** (`--seed-list 1,7`), 1 thread each, not pinned to CPUs, at most 150 minutes
     each. This is the build in `build/45F_5g`:
     - **seed 7 passed** in 127 minutes:
       - clocks: dp 127.3 MHz (needs 125), sys 70.2 (62.5), dp_full 358.6 (250), RGMII 262.3/209.9, REF_MON 413.9;
       - the dp/dp_full crossings 1.23 and 1.20 ns (limit 2.0); 10 global clocks;
       - 33,373 LUT4 (76.1 %, 142 fewer than with `Delay196`), 19,667 FF, 96/108 BRAM, 8 MULT, 116 I/O;
     - seed 1 routed in 32 minutes but missed dp (120.5 MHz);
     - the LPF matches the board's (02:02 plan; the file was rewritten at 05:18 and 06:52 with the same balls);
     - the SDR PHY's 39 pads are all registered in their I/O cells (section 15);
     - REF_MON enters on its PCLK pin (L20, PCLKT3_1) and is promoted to a global; PPS_GPSDO's IDDRX1F is in L18's
       IOLOGIC.
   - **The firmware** (`firmware/build/45F_5g/firmware.fbi`, 29.2 kB) builds against this build's headers.
   - **08:13-13:17: seeds 1-4 with the registered mode-3 compare** (router1, 1 thread each, 2 at a time, at most
     150 minutes each; `build/history/build_45F_5g_startctl_router1_4seeds.log`).
     - **None finished routing.** At the limit each had routed for 7,600-8,100 s and still had 95k-136k arcs left.
     - The machine's load was 60-69 on 32 cores, so each run had about half a core. On top of that, router1
       crawls on most placements since the SDRAM swap.
     - The plan was unchanged (rewritten at 12:37 with the same balls; the LPF still matches).
   - **Since 13:20: router2 on seeds 1 and 2** (`build.py --router router2`, the same budget and limit; log
     `build/build_45F_5g_startctl_r2.log`). The numbers land here when it finishes.
   - (`build/45F_5g` held the 08:03 seed-7 bitstream until the 17:29 build below replaced it; that one is in
     `build/history/45F_5g_replan_seed7_before_startctl_fix.*`.)
   - **Two earlier builds were stopped**, each having read a plan that then changed:
     - 20:14, before the SDRAM swap;
     - 20:34, before the replan. Its seed 1 passed in 15 minutes (dp 131.1, sys 76.5 MHz;
       `build/history/45F_5g_sdram_swap_seed1.log`). Seeds 2 and 3 were still in nextpnr's router after 5 hours,
       hence the limit.
7. **Docs:** sections 2, 8, 11-15 here; `RECORDER_PLAN.md` 9 (the freed balls, with their pads).

**The rp8 pair twists (2026-11-26, the coordinator, from the board's pair-twist check):**
- **TX0 and TX1** (DCU0 CH0/CH1 -> flip-flops A/B) are swapped at C201/C202 and C301/C302. Both lanes' TX is
  inverted at DCU0's inputs (section 8, "Polarity").
  - Why not the existing per-lane `txpol` bits: they act before the lag checker, the monitor's references and the
    TX2 test-port mirror, so each of those would have turned inverted. The firmware also rewrites `txpol` from its
    lane config at boot.
- **RX2** (DCU1 CH0, the monitor sampler) is swapped after C1423/C1424. It is negated where the stream enters the
  monitor path (`cores/monitor.py` SamplerInput), so the snapshots (capture lane 1, the path built on the 45F) and
  the correlator both get it. It is a fixed negation in the fabric, not an SCI write.
- **CLK_SM** is inverted at C1421/C1422: a static 100 ps offset. No logic change; section 10 says what it does to
  the ratio's phase.
- **REF_MON** is inverted too: an edge counter, no change.
- **The board facts** are in one table, `dc_platform.SERDES_INVERT`.
- **The test:** `sim/run_polarity.py` (in `./run_tests.sh`), 11 checks:
  - on the real `Lane`, looped through a model of the swapped pair:
    - `tx_pins` is NOT `tx` every cycle (the control lane: `tx`);
    - the lag checker locks normal with no errors, with the user's `txpol` 0 and 1;
    - the control lane on the same board locks inverted;
  - `SamplerInput` negates RX2 every cycle;
  - on the 45F SoC as elaborated:
    - both lanes have the inversion and DCU0 is driven from `tx_pins`;
    - the monitor stream is the negated one, and the snapshots take it;
    - `datapath_info` reads [16]/[17].
  - Mutation checks fail it: DCU0 driven from `tx`, or RX2 not inverted in the table.
- **Found on the way, fixed:** the lag checker's search FSM ran in `sys`, not `dp` (section 8).
  - In hardware the two clocks are unrelated (CLK25's PLL, and the DCU's TX clock). Its candidate lag crossed into
    the dp pipeline, and the dp error and activity counts into its accumulators, with no synchroniser and no
    timing; it also summed every other word.
  - The testbenches clocked `sys` at exactly `dp` / 2, so they never showed it.
  - The code was written for `dp`: its 9-cycle settle and its 54 us per 520 bits are dp numbers. The FSM is now
    `ClockDomainsRenamer("dp")`.
  - `tb_datapath`'s lag-checker checks (lock, lags, the 5 counted errors, the inverted re-lock) pass.
- **The build:**
  - **router2 trial** (13:20, on the netlist before these changes): seed 1 routed in 130 s, where router1 had
    finished none in 150 minutes, but missed timing (dp 121.1, sys 58.0 MHz). So router2 is faster here but
    weaker on timing. Stopped when the netlist changed (`build/history/build_45F_5g_startctl_router2_trial.log`).
  - **13:40-17:29: router1 on seeds 1-4**, 1 thread each, 2 at a time, at most 150 minutes (log
    `build/build_45F_5g_rp8.log`). **This is the build in `build/45F_5g`.**

    | Seed | Routed | dp (needs 125) | sys (needs 62.5) |
    |---|---|---|---|
    | 1 | 36 min | 133.5 MHz | 73.0 MHz |
    | 2 | stopped at 150 min, 27,327 arcs left | - | - |
    | 3 (kept) | 41 min | 133.9 MHz | 73.7 MHz |
    | 4 | stopped at 150 min, 17,730 arcs left | - | - |

    - Seed 3 in full: dp_full 344.6 MHz; RGMII 242.1/192.8; REF_MON 460.6; dp/dp_full crossings 1.25/1.00 ns; 10
      global clocks.
    - Utilisation: 33,654 LUT4 (76.8 %; +281 for the compare's register, the FSM's move and the inverters),
      19,716 FF, 96/108 BRAM, 8 MULT, 116 I/O.
    - The LPF matches the board's ball for ball. All 39 SDRAM pads have their registers in their I/O cells (CLK on
      D7 in ODDRX1 mode). REF_MON is on its PCLK input, as a global; PPS_GPSDO's IDDRX1F is in L18's IOLOGIC.
    - The firmware rebuilds against it (29.2 kB). `docs/BUILDS.md` and `docs/REGISTERS.md` are regenerated
      (`datapath_info` [16]/[17]).

**Still open:**
- **The 45F's routability since the SDRAM swap:**
  - dp's slack is back to 7.1 % with the registered compare (the 17:29 build below), against 1.9 % before it.
  - Routing still finishes on only some seeds within 150 minutes on one thread: 2 of 4 now, 2 of 10 before the
    compare. Before the swap, 8 of 8 passed in 7-15 minutes.
  - More seeds or threads, once the routing agents free the machine, would widen the choice.
  - **Done (2026-11-26, the coordinator's request): mode 3's compare is registered.** The limiting path was the
    start control's (`cores/timing.py` StartControl): the 48-bit `count == target` compare fed `armed` and `start`
    in the same cycle.
  - **How:** a register `count_p1` holds count + 1 (loaded with count + 2, reset to 1), and `hit` registers
    `count_p1 == target`, i.e. count == target - 1 one cycle early. The start lands on the same count.
  - **Why count + 1 rather than target - 1:** the same compare, but a registered target - 1 would need the target
    steady for 2 cycles instead of 1, and would misfire in the first cycle after a dp reset.
  - **What it relies on:** Timebase's count advances by 1 every cycle (never loaded) and resets to 0 in the same
    domain; the target is unchanged in the cycle before the hit (a CSR through a MultiReg, set before the arm).
  - **Proof:** `sim/run_startctl.py` (in `./run_tests.sh`) builds the new and the old (verbatim) start control side
    by side and compares every output every cycle. Its scenarios: a future target; arm and target in the same
    cycle; arm on the target cycle; a past target; re-arms (while armed, after a start, retargeting while armed,
    cancel then arm); the 48-bit wrap with targets 0, 1, 2^48 - 1 and 5; a dp reset then an arm in the first
    cycle with targets 0, 1 and 3; modes 0 and 1. Result: 19 checks, 0 mismatching cycles in 1,178.
  - Two broken versions fail the test: comparing `count` itself (a start one cycle late), and `count_p1`
    resetting to 0.
  - `tb_datapath`'s mode-3 start at a programmed count (through the real Timebase) still passes.
  - The build is in the next item.
- **Hardware** (none of this is on a board):
  - the TCA6416A's register pairs and its repeated-start read through libbase's bit-banged master, on the same bus as
    the pMCU (which stretches the clock);
  - the sequence on a scope: LEN rising last, no line high before the configuration write.
- (Done: **the SDRAM ball swap** landed at 20:31; the LPF still matches and the 45F was rebuilt on it, section 15.)
- **P21, for later:** `cmd.c` reports a failed `hw_delay_set` (an I2C NAK from U107) as `ST_TIMEOUT`.
  `ST_I2C_NAK` would be the right status. The status codes are part of the host tool both boards share (PARITY
  P21), so the coordinator keeps it as `ST_TIMEOUT` for now; change it together with the pod's tool.

## 18. ALERT_N and MON_SEL leave the FPGA (2026-11-27)

The coordinator's item 4 (2026-11-27) takes lines off the cold slot. On the FPGA side, two balls go:
- **ALERT_N** (U18, and its 10 k pull-up R404);
- **MON_SEL** (P20).

PMCU_NRST (P19, open drain), GNSS_EN (R20) and TRIG_OUT (A2; only its jack moves) are unchanged. The pin plan
(`../build/fpga_pins.json`) and `dronechirp_ecp5.lpf` (`gen/lpf.py`'s) already lack both balls; every other ball is
unchanged.

**ALERT_N: polled over I2C instead (A1).**
- **The gateware:**
  - `pinmap.py` no longer asks for `pod.alert_n`, and `dc_platform.py` has no `alert_n` subsignal.
  - `cores/podio.py` drops `alert_n`, `alert_seen`, `alert_count` and `control.alert_clear`.
  - The other fields keep their offsets (status [0] tx_en_pin, [3] pwr_st), so `podio_control` and `podio_status`
    stay at 0xf0007800/04, and no CSR address moved (`docs/REGISTERS.md`).
- **The firmware** (`firmware/pmcu.c` `pod_alert_poll()`, from the main loop and the PC model's) reads the pMCU's
  STATUS (0x4006) and ALERT_LATCH (0x401A) every 100 ms: two 2-byte reads, about 1.1 ms of the 100 kHz bus.
  - The pMCU now latches exactly what ALERT_N showed. Its CONTROL[8]-[11], the pin's old masks, decide which optional
    events the latch takes (firmware/README.md), so a non-empty latch is an alert.
  - **The latch is cleared the way the pMCU defines:** each poll that finds bits writes them back (write 1 to clear),
    so nothing newer is lost. The bits go into a collected set.
  - A lasting condition is latched again at once and found by the next poll, so the alert stays "active", and the
    count moves only when an alert begins (a poll finding bits after one that found none), as ALERT_N's falling edges
    did.
  - STATUS's `pod_status` keeps its bits: [1] 1 = no alert (ALERT_N high), [2] seen, [31:16] the count; plus [4],
    the last poll was answered. `pmcu_status` is the 10 Hz poll's.
  - **New command `ALERT`** (0x35; `dctx_ecp5.py alert [--clear]`): the last STATUS and latch, the collected bits,
    the count, the flags and the poll's age. `clear` resets the bits and the seen flag. `hw_pod_alert_clear()` is
    gone with the CSR.

**MON_SEL: U107's P16 (M1), and the polarity fix.**
- **The switch:** P16 drives the PE42540 U1402's V1. Its V2 is grounded, so Table 5 gives V1 0 RF1 and V1 1 RF2.
  RF1 is channel A's post-filter tap and RF2 channel B's (`gen/sch_telem.py`).
- **The bug:** the old ball was driven inverted (`~mon_sel`, "high channel A"), so CSR 0 selected channel B against
  that table and docs/INTERFACES.md 6. **Now 0 = P16 low = channel A, 1 = P16 high = channel B**, for the CSR, the
  `MON_SEL` command and `MON_START`'s `mon_sel`.
- **The gateware:**
  - `soc.py` no longer requests a `mon_sel` pad, and `pinmap.py` lists no MON_SEL, so no provisional ball can be given
    to it.
  - The CSR stays as the record of the channel asked for: `mon_ctl.sel`, or the correlator's `control[20]`.
- **The firmware:** `hw_mon_sel()` (`hw_soc.c`; `hw_mon_config()` calls it too) writes the CSR, then
  `mon_sel_write()` in `delay.c`, the code the SoC and the PC model share:
  - the output register 0x03 bit 6 first, then P16 an output (0x07 bit 6 = 0): no port is ever driven with the
    power-up 1;
  - every 0x03 write carries the MON_SEL bit (`port1()`), so a delay set never moves the switch;
  - **the delay word off** (`hw_delay_enable(0)`) turns every port to an input except P16 once it is driven:
    configuration 0xFF/0xBF, so MON_SEL keeps its channel while the delay chip is undriven. U1402 is on +3V3 and U107's
    ports on +3V3_DLY, so driving V1 cannot back-power the switch.
  - Before the first drive (power-up), all ports are inputs and R1413 (10 k down) gives channel A, CSR 0's channel.
  - The boot's delay enable drives P16 at 0.
  - After U107's own power-on reset P16 is an input (channel A) until the next `MON_SEL` or enable.
  - `MON_SEL`'s reply now has `applied`: P16 read back from the input port (0xFF if U107 does not answer). A NAK
    returns `I2C_NAK`, and a sel above 1 returns `BAD_ARG`. `dctx_ecp5.py monsel A|B`.
- **The mapping test:** `tools/test_dctx_ecp5.py`'s `test_mon_sel_csr_to_channel`. The PC model has U1402 behind
  P16's pin, and the test checks:
  - 0 -> channel A, 1 -> channel B, with the delay word driven and undriven;
  - P16 in every port-1 write of a delay set;
  - configuration 0xBF with the word off;
  - the expander's reset, then re-driven;
  - `MON_START`'s path;
  - no glitch and no LEN race.
- `test_alert_poll` checks the poll: a one-off event (seen, counted once, the latch cleared once), a lasting one
  (one alert, active throughout, pod_status [1] low), its end, and the clear. `test_delay_expander_order` now expects
  0xBF, not 0xFF, for port 1 with the word off. Host tests: 39, all pass.

**The build** (2026-11-27 08:09, 45F_5g, seed 3 alone, router1, 1 thread: 55 min; `docs/BUILDS.md`, `docs/REGISTERS.md`
regenerated) **meets timing**:
- **dp:** 131.2 MHz against 125, a 5.0 % margin (the 2026-11-26 build's seed 3 had 133.9; placement moved with the two
  balls gone).
- **sys:** 73.9 MHz against 62.5.
- **The rest:** dp_full 381.4 against 250; eth_ref 202.8 and eth_rx 236.8 against 125; the DCU meters 837.5-875.7
  against 250; P2C_CLK 837.5 against 312.5.
- **dp/dp_full crossings** 1.00 and 1.04 ns (limit 2.0); 10 of 16 globals.
- **Utilisation:** 33,612 LUT4 (77 %) and 19,671 FF; I/O 114 (116 before).
- **The firmware** builds against it: 30,024 B. `./run_tests.sh` passes all ten.

## 19. First-bitstream safety: WDT_KICK, PMCU_BOOT0, the pMCU's bootloader, the flash map (2026-12-01)

For netlist rp15 (`../build/frozen_hw_rp15`). The whole story, with the release and bring-up steps:
`../docs/RECOVERY.md`; the interface: `../docs/INTERFACES.md` 7.

**Pins.** WDT_KICK (V1) and PMCU_BOOT0 (P20) were in the board's LPF but not in the gateware. Both are in `pinmap.NETS`
and `dc_platform.py` now (LVCMOS33, 4 mA, slow, as the board's LPF), and `pins_provisional.json` is again a copy of
`../build/fpga_pins.json` (153 nets: these two in, ALERT_N and MON_SEL out). V1 is in bank 8 (D4/IO4): `pinmap.check()`
lets WDT_KICK use it. The generated LPF agrees with the board's ball for ball (`tools/lpf_compare.py`: 116 common, 0
mismatches).

**WDT_KICK's kicker** (`cores/wdt.py`, in `soc.py` and, free-running, in `tools/dcu_smoke.py`). It toggles at 4 Hz only
while it holds a lease: a 60 s boot grace from the FPGA's reset, then a 2.15 s lease each time the firmware writes the
key "KICK" to `wdt_kick` (its main loop does, every 100 ms: `safety.c` `wdt_service()`). "STOP" stops it until the
next reset. A hung CPU stops the pin within one lease; the MAX6369 (armed by the pMCU's WDT_EN, rp15) reloads the FPGA
10-30 s later. `sim/run_wdt.py` checks it in Icarus (9 checks).

**PMCU_BOOT0** is PodIO CONTROL[5] (CONTROL[4] is PMCU_NRST); `hw_pod_set()` keeps both. `recover.c` sequences them:
BOOT0 high, NRST low 2 ms, released, BOOT0 high 10 ms more, low.

**The pMCU's ROM bootloader** (`firmware/recover.c`, an STM32 I2C bootloader client after ST AN4221 and AN2606 48, at
0x51 on the FPGA's own I2C): Get, Get ID, Read Memory, the no-stretch Write Memory and Erase (BUSY polled; the
stretching ones if not listed), Go. In by BOOT_KEY when the pMCU's firmware answers, else by the pin, or already there
(blank); out by a PMCU_NRST pulse, then Go if the ROM still answers (a pMCU flashed blank keeps its EMPTY flag until a
power-on, RM0444 2.5.4; `pod_reset()` sends Go too). It erases only the pages an image covers, never page 63 (the
pMCU's CAL block). Images: staged over UDP (`pmcu-image load`), the flash's `pmcu` region, or the golden copy. Raw
I2C frames on the SoC are `hw_soc.c`'s own bit-banging of the i2c0 CSRs (libbase's reads always send a sub-address).
`sim/stm32_bl.c` models the bootloader strictly (framing, checksums, alignment, BUSY, the 1 s inter-frame time-out, the
CAL page) for the tests.

**No pMCU reset while BOOT_OPT says WAITING** (its state [7:4] = 1: the option bytes are about to be written).
`pod_reset()`, the BOOT_KEY and the pin read BOOT_OPT first (three tries) and refuse with BUSY; with the pMCU silent,
the value it gave in the last 10 s decides (BOOT_OPT is polled at 1 Hz with the power block).

**The watchdog's arm state through the pMCU:** `WDT` / `dctx_ecp5.py wdt arm|disarm [--save]` writes CONTROL[13]
(read-modify-write, the self-clearing bits not written back); `--save` writes CAL_WDT_ARM (0x40A8) and then CONTROL[15]
(CAL_SAVE, waited for). `wdt` reads CONTROL, BOOT_OPT ([13] WDT_EN as driven) and CAL_WDT_ARM.

**The flash map** (section 1's table; `soc.py` `FLASH` gives `FLASH_GOLDEN_OFFSET` and the rest): the firmware erases
and writes only inside [0x200000, 0xE00000) (`safety.c` `flash_writable()`, the same code on the SoC and in the PC
model), and `pat_slots()` stops at the golden region (176 slots). The flash's own block protection over 0xE00000-0xFFFFFF
(SR1 = 0x10, CMP 0) is set at boot only if it differs, through the LiteSPI master's CSRs (`hw_flash_sr_read/write`),
never with SRL, never touching QE; `FLASH` / `dctx_ecp5.py flash` reports it. Two fixes on the way:
- **The BIOS wrote the status registers at every boot** (liblitespi's generic quad enable for a module that names no
  method: 01h 43h 07h, which unprotected the golden region and set SRL). `soc.py` drops `SPIFLASH_MODULE_QUAD_CAPABLE`;
  the W25Q128JVSIQ has QE = 1 from the factory. The BIOS is 264 bytes smaller (42,028).
- **`hw_flash_write()` failed every write on the SoC:** it took `spiflash_write_stream()`'s byte count for an error.

**Host tool:** `wdt`, `flash`, `pmcu-image [load|pack]`, `pmcu-flash`, `pmcu-boot`. **Tests:** 12 new host tests
(51 in all) and the kicker's testbench; `docs/RECOVERY.md` 5 lists what each proves, and what is not simulated.

**Firmware:** builds for the SoC (`make SOC=../build/45F_5g`: 38,968 bytes, was 29 kB).

**Bitstream (2026-12-01 20:45, seed 3, 4 threads, nice 15, 37.7 min): timing met.** dp 133.82 MHz (needs 125), sys 70.33 (62.5), dp_full 344.2 (250), RGMII RX 191.6 and TX 197.1 (125); 10 of 16 globals; dp/dp_full crossings 1.28 and 1.05 ns (limit 2.0). 33,631 LUT4 (76.7 %), 19,820 FF (45.2 %), 96 of 108 block RAMs, 116 of 245 I/O (WDT_KICK and PMCU_BOOT0 added). BIOS 42,028 of 49,152 bytes. Against the build before (`build/history/45F_5g_before_wdt_2026-12-01.txt`): +19 LUT4, +149 FF, dp +2.6 MHz, sys -3.6 MHz (still 12.5 % over). `build/45F_5g/gateware/dronechirp.bit`; the firmware `firmware/build/45F_5g/firmware.fbi` (38,968 bytes).

## 20. The block RAMs on the DCU's clock are shut around every reset (2026-12-25)

**Why.** On the sister pod (a Zynq-7000) a transmitter reset sometimes damaged the pattern memories: 1 reset in 20 to 1 in
2400 left wrong bits until the pattern was written again. Those block RAMs were read on the transceivers' word clocks with the
enable always on. Taking the enable away before the reset gave 0 in 48,576. This gateware had the same arrangement.
**What was hit there, measured later the same evening:** all 662 wrong words were in the copy that a checker reads on its
receiver's recovered clock, while the PLL that both directions share locked again and the read address was moving. No copy that is
sent was hit in the builds that could tell. Holding that recovered clock until the PLL had lock ended it (0 of 96 looks against 70);
holding the transmit clocks did nothing. This design's default build reads no block RAM on a recovered clock (`soc.py --rx-clock
recovered` was not looked at), so its case is weaker than the pod's: the gate is cheap insurance.

**Is the ECP5's block RAM known to do this? Possible, not proven.**
- Nothing on disk says so: not the data sheet (FPGA-DS-02012 section 2.8), nor the sources of Yosys, nextpnr, Trellis, LiteX.
- The data sheet sends the reader to the memory guide, FPGA-TN-02204, which is not in `../datasheets/`. **Read it.**
- What supports it: the block RAM registers its address and enable on the clock like the Xilinx part, with set-up and hold
  times and a shortest clock pulse (0.61 ns at grade 8, Trellis's timing data). A reset breaks all of these.
- What speaks against: another project's block RAMs on a transmit word clock, enable always on, took no damage in 25,200
  resets on a Zynq-7000 and 25,200 on a Zynq UltraScale+. And no memory on the pod's transmit word clock was seen damaged.
- **What `dp` has in common with the clock that did it:** it is the DCU's TX PLL's clock, through CLKDIVF /2. No EHXPLLL is in the path, but the
  TX PLL itself is the one that locks, and `dp` runs while it does. Until now the addresses were at least held still then
  by the `dp` reset, so the moment of the reset was the main exposure.

**The memories of the 45F build** (96 block RAMs; `python3 tools/ebr_ports.py` lists every port of a build):

| Memory | Blocks | Clock | What a wrong word would do | Now |
|---|---|---|---|---|
| the patterns, two lanes | 50 | read on `dp` | wrong bits in every pass, until the pattern is loaded again | gated; `memcheck` |
| the DDC's NCO tables | 2 | read on `dp` | **a wrong sine for ever:** they come with the bitstream and nothing wrote them | gated; `memcheck` can also write them |
| the capture FIFOs | 10 | written on `dp` | a wrong word in a capture that the reset spoils anyway | as before |
| the BIOS ROM | 20 | read on `sys` | no boot; the BIOS checks its own CRC and says so | `sys`'s PLL is never reset by software |
| the CPU's RAM and caches, the Ethernet buffers | 14 | `sys` | written again at boot and in use | as before |
| `lag_history` (LUT RAM) | 0 | `dp` | written afresh all the time | as before |
| the correlator's `mon_nco` (not in the default build) | - | read on `dp`, both ports | a wrong sine for ever | gated; no way to write it again |

**When `dp` goes bad:**

| Event | Announced? | Are the memories shut in time? |
|---|---|---|
| `dcu restart`, or software's reset of the SoC | yes | yes: 64 `sys` cycles (1 us) before |
| power-up, the bitstream's load | the enable starts at 0 | yes |
| the TX PLL loses lock by itself, or SCI writes to its registers | no; seen up to 500 us late | **no.** Shut when seen; `mem_suspect` is set |
| the firmware resets or reflashes the pMCU, which stops the LMX2572 | yes, since 2026-12-25 | yes: the firmware shuts them first and restarts the DCU afterwards |
| the LMX2572 is re-locked by anything else, or the reference vanishes | perhaps not at all: the TX PLL may follow | **no.** Shut the memories first |

- Restarts of a receiver or of DCU1 do not touch `dp`.
- **Before re-programming the LMX2572 or changing its reference on purpose:** set `dcu_control` bit 16 (`mem_shut`:
  `dctx_ecp5.py wr 0xf0002814 0x10030`). When it has locked again: `dcu restart`, which also ends the shutting.
- A step of the delay word moves the DCU's reference too (10 ps a step in the eye scan). It is not gated. Run `memcheck`
  after the first scans.
- After any loss that was not announced: `memcheck --repair`, or load the patterns again.

**The gate** (`cores/memgate.py`, `DCUInit` in `dcu_raw.py`, the CRG in `soc.py`):
1. A request to restart, or to reset the SoC, first takes the enables away through two flip-flops in `dp`.
2. The reset comes 64 `sys` cycles (1 us) later.
3. The enables' flip-flops stay cleared until the TX PLL has been locked for 2^20 `sys` cycles (16.8 ms).
4. They come back after the serializers' sync, and `tx_ready` 64 cycles after that.
- While the enables are off the player sends zeros, not the last word over and over.
- Software's reset of the SoC no longer goes to the `sys` PLL's reset pin (it had no effect there: the primitive's
  `PLLRST_ENA` is off). It is stretched and leaves a flip-flop, so it is free of glitches.

**The check, and the repair.** `dctx_ecp5.py memcheck` compares both patterns with the copy they were loaded from, and the NCO
tables with the firmware's own. `memcheck --repair` writes what is wrong again. `info` says when it is needed. The NCO
tables' second port (`ddcs_table_*`) is new. For `mon_nco` the check would be a run on the TX words compared with
`tools/monlib.py`'s bit-exact model; it is not written.

**Proven in simulation** (`sim/run_memgate.py`; no board exists): the real CRG, DCU sequencer, players, DDC and a boot ROM are
synthesized for the ECP5, and every block RAM is replaced by a watcher that looks for clock edges too close together, and for
inputs that change at an edge, with the enable on.
- With the gate no bad edge meets an open memory: at power-up, in four restarts, three resets of the SoC, one inside a
  restart, one while the PLL locks, when the firmware stops the reference on purpose, and when a dead clock comes back wild.
- The gateware before this change fails the same test.
- When the PLL loses lock unannounced, bad edges do reach the open memories until the loss is reported. No gate can stop that.

**Not built, proposed: a DCCA to stop the clock itself.** The ECP5 can hold a global clock still without a glitch
(DS-02012 2.5.1.1). It would protect every memory on `dp` at once, writes too. Reasons to wait:
- all that has to last on `dp` is already gated;
- the serializers' sync toggle and `tx_idle` are timed in `dp`, and would first have to move to `dp_full`;
- the `dp` clock meter would be blind while the PLL locks;
- nextpnr has no timing for the DCCA's enable.
It costs no extra global clock: nextpnr puts a DCCA on each one anyway. `MemGate`'s signal can drive it if the first board
shows damage in spite of the gate. A DCSC does not fit: it needs both of its clocks running to switch cleanly.
