# DroneChirp-ECP5: recovery with nobody nearby

How the board comes back from a bad bitstream, a hung design or a pMCU that does not answer, without a person, a USB
cable or a JTAG pod; how the golden image is released; and how bring-up arms the watchdog. The hardware is netlist
rp15 (`build/frozen_hw_rp15`), unchanged in rp16, rp17 and rp18, the current netlist (`build/frozen_hw_rp18`); the interfaces are `docs/INTERFACES.md` sections 3, 7 and 8. The code:

| Piece | Where |
|---|---|
| The flash map | `gateware/soc.py` `FLASH` (the SoC's `FLASH_*_OFFSET` constants); `firmware/sim/hw_sim.c` mirrors it and a test checks the two agree |
| The firmware's guard on erase and write, the block protection, the kicks | `gateware/firmware/safety.c`, `safety.h` |
| WDT_KICK's kicker | `gateware/cores/wdt.py`, in `soc.py` (and free-running in `tools/dcu_smoke.py`) |
| PMCU_BOOT0 and PMCU_NRST | `gateware/cores/podio.py` CONTROL[5] and [4]; `firmware/hw_soc.c` `hw_pmcu_boot0`, `hw_pmcu_reset` |
| The pMCU's ROM bootloader client | `gateware/firmware/recover.c`, `recover.h` |
| Its model, for the tests on a PC | `gateware/firmware/sim/stm32_bl.c` |
| Host commands | `gateware/tools/dctx_ecp5.py`: `wdt`, `flash`, `pmcu-image`, `pmcu-flash`, `pmcu-boot` |
| The pMCU's side (WDT_EN, CAL_WDT_ARM, BOOT_OPT, BOOT_KEY) | `firmware/src/regs.h`, `config.h` (FG2's) |

## 1. The flash map (W25Q128JVSIQ, 16 MB)

| Offset | End | What | Who writes it |
|---|---|---|---|
| 0x000000 | 0x1FFFFF | the working bitstream (2 MB; the 45F's is at most 9.74 Mb, today 0.94 MB) | JTAG only (the firmware refuses anything below 0x200000) |
| 0x200000 | 0x2BFFFF | the working firmware's boot image (`firmware.fbi`, 39 kB today), 768 kB | JTAG; the firmware may (nothing does yet) |
| 0x2C0000 | 0x2DFFFF | a pMCU image for `recover.c`: a 256-byte header (magic "DCPM", size, CRC-32), then up to 126 kB | the firmware (`pmcu-image load --save`) |
| 0x2E0000 | 0x2EFFFF | free | |
| 0x2F0000 | 0x2FFFFF | the config record (its own 64 kB block) | the firmware (`config save`) |
| 0x300000 | 0xDFFFFF | 176 pattern slots of 64 kB (slot n at 0x300000 + n x 0x10000) | the firmware (`pattern load --save n`) |
| **0xE00000** | **0xF7FFFF** | **the golden bitstream (1.5 MB)** | **JTAG only, at a release** |
| 0xF80000 | 0xFBFFFF | the golden image's firmware (its BIOS boots from here), 256 kB | JTAG only |
| 0xFC0000 | 0xFDFFFF | a known-good pMCU image, in the same format as 0x2C0000 | JTAG only |
| 0xFE0000 | 0xFEFFFF | free (protected) | |
| 0xFF0000 | 0xFFFFFF | the ECP5's jump block at 0xFFFF00 (TN-02039 6.1.3), its 64 kB block reserved | JTAG only |

The golden region, 0xE00000-0xFFFFFF, is kept twice over:
1. **The firmware refuses it.** `hw_flash_erase` and `hw_flash_write` (the SoC's and the PC model's) call
   `flash_writable()`, which accepts only ranges inside [0x200000, 0xE00000), the whole 64 kB erase blocks included;
   an empty range, a wrapping one, the bitstream and the golden region are refused. `pat_slots()` ends at the golden
   region: 176 slots (it was 208, the last 32 of them inside it).
2. **The flash refuses it.** The W25Q128JV's block protection with SR1 = 0x10 (SRP 0, SEC 0, TB 0, BP2:0 = 100) and SR2's
   CMP = 0 protects E00000h-FFFFFFh (its data sheet 7.1.8); the chip ignores any erase or program that touches it
   (note 5 there). The firmware sets it at every boot (`flash_protect()`, called from `main.c`), and writes the status
   register (06h, then 01h with one byte, non-volatile) **only if it differs**, so a boot loop cannot wear it out. It
   never sets SRL, so JTAG can always unprotect it (`openFPGALoader --unprotect-flash`), and never writes SR2's QE.
   If SR2's CMP is found set (it would invert the protection) SR2 is written with CMP clear and QE and the OTP lock
   bits as read; SR3's WPS (individual block locks) is only reported. `dctx_ecp5.py flash` shows the map, the three
   registers, the state found at boot (already set, written and verified, did not take, locked by SRL, no answer),
   and how many status-register writes the firmware has made since power-up; `flash protect` sets it again.

**A trap found on the way, now closed in `soc.py`:** the LiteX BIOS enables quad mode at every boot with a generic
sequence when the flash module names no method, and the W25Q128JV module names none. It sends 06h, then 01h 43h 07h,
which the JV takes as SR1 = 43h and SR2 = 07h (data sheet 8.2.5, Figure 9b): BP2:0 = 000 (the golden region
unprotected), SEC = 1, and SRL = 1 (the status register locked until power-off, so the firmware could not protect it
again), a non-volatile write at every boot. The board's part is the "IQ" ordering option, whose QE is 1 from the
factory (data sheet 7.1.4), so the SoC now drops `SPIFLASH_MODULE_QUAD_CAPABLE` and the BIOS writes no status
register at all. A board built with an "IM"/"JM" part (QE 0) would not read its firmware in quad mode: the firmware's
boot line and `flash` report "QE clear".

Also fixed in passing: `hw_flash_write()` treated liblitespi's `spiflash_write_stream()` return value (the number of
bytes written) as an error, so every flash write on the SoC (config, patterns) reported FLASH_ERROR. It now fails only
on -1 (the read-back did not match).

## 2. The three recovery paths

### 2.1 A bad bitstream: the golden image (no part)
The ECP5 loads 0x000000 at power-up. On a CRC error or a time-out while loading it (TN-02039 6.1.3) it loads the golden
image through the jump block at 0xFFFF00. The golden image is the same SoC built with `golden=True` (`soc.py --golden`):
its BIOS boots the firmware at 0xF80000 and its ident ends in "(GOLDEN)". Nothing in the working image's normal
operation can write the golden region (section 1).

### 2.2 A hung design: the watchdog on PROGRAMN (U1004, MAX6369)
- **rp15:** SET2 = DONE AND WDT_EN (U1005), SET0 = NOT SET2 (U1006), SET1 = +3V3. With DONE and WDT_EN both high the
  MAX6369 is in mode 110: a 10-30 s start-up delay in which edges are ignored, then a 10-30 s time-out on WDT_KICK
  (ball V1). Otherwise 011: disabled. A change applies 300 us later, and re-enabling starts the start-up delay again.
- **WDT_EN** is the pMCU's PA0 (10 k down, R1027). The pMCU's firmware drives it from CONTROL[13]; at power-up
  CONTROL[13] is the stored flag CAL_WDT_ARM (CAL + 0x28, 0001h = armed; anything else, an erased FFFFh included,
  off). BOOT_OPT (0x78) [13] reports it as driven. A blank pMCU, one in reset or in its ROM bootloader leaves PA0 to its
  pull-down: the watchdog is off then (which also keeps a long pMCU reflash from being cut short).
- **The kicker** (`cores/wdt.py`, in every bitstream): WDT_KICK toggles every 125 ms (4 Hz) only while it holds a lease.
  At the FPGA's reset it has a boot grace of 60 s (the BIOS, the firmware's DHCP of about 10 s, the pMCU's PLL up to 5 s
  and the DCU up to 3 s all come before the main loop). A write of the key 0x4B49434B ("KICK") gives a 2.15 s lease
  and ends the grace; the firmware's main loop writes it every 100 ms (`wdt_service()`), as do recover.c's long loops.
  So a CPU that hangs stops the pin within 2.15 s and the MAX6369 pulls PROGRAMN low 10-30 s later; a CPU that never
  reaches its main loop stops it at the end of the grace. A write of 0x53544F50 ("STOP") stops the kicks until the next
  reset (the bring-up test, and the golden image's way back: below). Any other value is ignored and counted. The test
  builds without a CPU (`tools/dcu_smoke.py`) toggle for ever. Status (`wdt_status`, and `dctx_ecp5.py wdt`): the pin,
  toggling, no lease since reset, stopped, free-running, the bad writes, the leases given.
- **Where the reload goes:** PROGRAMN reloads from the address the running image names (`ecppack --bootaddr`,
  TN-02039 6.1.3). The working image names 0xE00000, so a hung working image lands in the golden image. The golden
  image names 0x000000 and returns to the working image by stopping its kicks (`wdt stop`, or a policy in its firmware:
  section 4).
- **Taking it off by hand:** lift R1028 (0 ohm, WDO to PROGRAMN). Remotely: `dctx_ecp5.py wdt disarm --save`.

### 2.3 A pMCU that will not answer: its ROM bootloader (R444, R445 on PA14-BOOT0)
`recover.c` is an STM32 I2C bootloader client (ST AN4221; AN2606 section 48 for the G07x: I2C1 on PB6/PB7, which are
the FPGA's PMCU_SCL/SDA, 7-bit address 0x51, protocol V1.2 with the no-stretch commands; PID 0x460). The ways in, in
the order `pmcu-boot enter` (auto) tries them:
1. **Already there:** a blank pMCU starts its bootloader by itself (the empty check).
2. **BOOT_KEY:** if the pMCU's firmware answers at 0x31, a write of 0xB007 to BOOT_KEY (0x401E) makes it jump to its
   ROM; no reset, no option bit needed.
3. **The pin:** PMCU_BOOT0 high, PMCU_NRST low for 2 ms, released, BOOT0 high 10 ms more, then low (INTERFACES.md 7).
   It works once the pMCU's firmware has cleared nBOOT_SEL (BOOT_OPT [0] = 0; the factory value 1 ignores the pin);
   an ST-LINK that has touched the chip since power-up makes it ignore BOOT0 until the next power-on (RM0444 2.5).

**No reset by any path while BOOT_OPT's state ([7:4]) is 1, WAITING:** the pMCU is about to write its option bytes, and
a write cut short leaves it with read protection level 1 and boot forced to flash (RM0444 3.4.2), which nothing on the
board can undo. `pod_reset()` (`PMCU_RESET`), the BOOT_KEY and the pin all read BOOT_OPT first (three tries 30 ms apart,
the option write itself may hold the pMCU's I2C off) and refuse with BUSY; if the pMCU does not answer, the BOOT_OPT it
gave in the last 10 s (polled at 1 Hz with the power block) decides.

**Flashing** (`pmcu-flash FILE`, or `--source flash|golden`): the image is checked first (its CRC-32; its vector table:
the stack pointer in the G071's 36 kB of RAM, the reset vector a Thumb address in flash; `--force` skips the second
check), then: in; Get and Get ID (PID 0x460 or nothing is written); erase only the pages the image covers, in groups
of 16 (never page 63 at 0x0801F800, the pMCU's CAL block with its calibration and CAL_WDT_ARM, so no mass erase, and
images are limited to 126 kB); write in 256-byte frames (padded with FFh to whole double words; blank chunks skipped);
read back and compare (`--no-verify` skips it; on a difference it stays in the bootloader, where the heaters and the
watchdog are off); out by a PMCU_NRST pulse with BOOT0 low, and if the ROM still answers, Go 0x08000000. That last
step matters for a pMCU that was blank at power-up: its EMPTY flag is set only when option bytes load, and "the system
reset has no impact on this flag" (RM0444 2.5.4), so until a power cycle every reset starts the ROM again.
`PMCU_RESET` does the same (Go if the ROM answers after the pulse). Around all of it the delay chip is undriven and
TX_EN low while the pMCU's PLL is off, and the delay chip is driven again only when the PLL is locked (`pod_quiesce`,
`pod_resume`), as for any PMCU_NRST pulse. The images: `pmcu-image load FILE` stages one in the SDRAM over UDP
(`--save` also writes the flash's 0x2C0000 region); the golden region's copy at 0xFC0000 is written over JTAG at a
release. At 100 kHz a 46 kB image takes about 10 s (erase, write and read-back).

**What the bootloader does to the board** (INTERFACES.md 8): HEAT_ARM and WDT_EN rest low (every heater off, the
watchdog off); PLL_CE low (REFCLK and P2C_CLK stop, the DCU loses its reference); PA9/PA10 high or pulled up (the
heater set lines, held off by HEAT_ARM); the sensors' bus unusable. So a reflash is a maintenance operation with
nothing transmitting.

## 3. Bring-up: arming the watchdog
1. Load a production bitstream and firmware into the flash (JTAG; every bitstream has the kicker since 2026-12-01).
2. `dctx_ecp5.py wdt`: the kicker toggling on leases (not in the grace), the leases counting about 10 a second; the
   pMCU's CONTROL[13] disarmed, WDT_EN low, CAL_WDT_ARM 0x0000 (or 0xFFFF on a fresh CAL page: off too).
3. `dctx_ecp5.py wdt arm` (now, not stored): BOOT_OPT [13] high. Leave it a minute: nothing reloads.
4. `dctx_ecp5.py wdt stop`: the FPGA reloads 10-30 s later (STOP ends the toggling at once). With the working image
   packed with `--bootaddr 0xE00000` it comes up as the golden image (`info` shows "GOLDEN"); without a golden image
   or multiboot packing, it reloads 0x000000. The pMCU is not reset by this and keeps WDT_EN high; the new image's
   60 s grace covers the MAX6369's new start-up delay.
5. `dctx_ecp5.py wdt arm --save`: CAL_WDT_ARM = 0001h and the CAL block saved (CONTROL[15]); from now on the watchdog
   is armed at every power-up. `wdt disarm --save` undoes it, remotely.
6. The pMCU's own watchdog test is separate: BOOT_KEY 0x0D06 (its firmware, `regs.h`).

## 4. Releasing the golden image (not built yet: what it needs)
The golden build and the multiboot packing follow later; this is what they need. All of it is JTAG work at a bench.
1. **Build the golden SoC:** `soc.py --golden` gives the boot address 0xF80000 and the ident; `build.py` does not take
   it yet (add `golden` to its `EXTRA`, writing to `build/45F_5g_golden`). The golden image should be the plainest
   build that keeps the network up (UDP server, flash, pMCU, WDT kicker): nothing in it may depend on the working
   image's config beyond the network addresses it reads from 0x2F0000.
2. **Its firmware:** `make -C firmware SOC=../build/45F_5g_golden`, the same code; it boots from 0xF80000. A golden
   firmware policy to decide: after how long, without a host's command, it stops its kicks to retry the working image
   (`hw_wdt_stop()`; with the watchdog armed that reloads 0x000000 10-30 s later). Without such a policy the board stays
   in the golden image until a host acts.
3. **Pack both with multiboot addresses:** the working bitstream `ecppack --bootaddr 0xE00000 ...` (a PROGRAMN reload,
   the watchdog's, goes to the golden image); the golden bitstream `ecppack --bootaddr 0x000000`. Then Trellis's
   `ecpmulti --input working.bit --golden golden.bit --goldenaddr 0xE00000 --flashsize 128 --output multi.bin` makes
   the jump block (check its output: the 256 bytes at 0xFFFF00 must jump to 0xE00000; `ecpmulti`, Trellis 1.4-86 here,
   takes `--input`, `--address`, `--golden`, `--goldenaddr`, `--flashsize`). Write only the pieces, never the whole
   16 MB image (it would erase the config and the patterns).
4. **The pMCU's golden image:** `dctx_ecp5.py pmcu-image pack ../firmware/build/firmware.bin -o pmcu_golden.bin` (a
   256-byte header with magic, size and CRC-32, then the image).
5. **Write them over JTAG** (FT2232H channel A), unprotecting first:
   ```
   openFPGALoader -c ft2232 --unprotect-flash -f -o 0xE00000 golden.bit
   openFPGALoader -c ft2232 -f -o 0xF80000 --file-type bin golden_firmware.fbi
   openFPGALoader -c ft2232 -f -o 0xFC0000 --file-type bin pmcu_golden.bin
   openFPGALoader -c ft2232 -f -o 0xFFFF00 --file-type bin jump.bin        # the last 256 bytes of multi.bin
   openFPGALoader -c ft2232 -f working.bit                                  # 0x000000, packed with --bootaddr
   ```
   (`--unprotect-flash` clears BP; check afterwards that it left SR2's QE set: `dctx_ecp5.py flash` reports "QE clear"
   otherwise.)
6. **Power-cycle or reboot:** the firmware sets the block protection again at boot (`flash` shows "written and
   verified", then "already set" on later boots). `pmcu-image` shows the golden pMCU copy valid.
7. **Prove each path on the bench before the field:** a corrupted working bitstream at 0x000000 (one byte flipped:
   CRC error) comes up golden; `wdt stop` with the watchdog armed comes up golden; `pmcu-flash --source golden`
   restores the pMCU.

## 5. Tests (no board)
- `gateware/run_tests.sh`: `sim/run_wdt.py` checks the kicker in Icarus with its times scaled down (9 checks: the boot
  grace and its end, one lease and its end, kicks keeping it going, a wrong key ignored and counted, STOP holding
  through a later KICK, a reset restarting the grace, free-running).
- `tools/test_dctx_ecp5.py` (the firmware on a PC against `hw_sim.c` and `stm32_bl.c`): the flash map in `soc.py` and
  the model agree (176 slots); a pattern saved to the last slot leaves the golden region's CRC unchanged, with and
  without the block protection, and slot 176 is refused; out-of-range erases and writes are refused (one byte into
  the golden region, the bitstream, empty and wrapping ranges); the protection is set at boot, left alone when right
  (no status-register write), written once after a JTAG unprotect, reported locked with SRL, and CMP cleared with QE
  kept; PMCU_RESET and every RECOVER path refuse while BOOT_OPT says WAITING (also with the pMCU silent), with no
  pulse; recover.c flashing the pMCU's real firmware image (BOOT_KEY in, PMCU_NRST out, BUSY polled, the CAL page never
  touched, no protocol error or I2C time-out), from the flash's region and the golden copy, a blank pMCU (out by Go,
  and PMCU_RESET's Go after it), a hung one (the pin: NRST low 2 ms, BOOT0 held 10 ms after), the refusals (page 63,
  more than 63 pages, misaligned writes, an image without a G0 vector table), and the resync after a Get of another
  length; the kicker's leases from the main loop, `wdt arm/disarm` with and without `--save` across a pMCU reset, and
  STOP.
- **Not simulated** (check on the bench, CLAUDE_PCB.md section 9): `hw_soc.c`'s raw I2C frames and its LiteSPI master
  sequences against the real chips; the real bootloader's answers to a read of the wrong length; the MAX6369's timing
  and PROGRAMN; `ecppack --bootaddr` and `ecpmulti`'s jump block; openFPGALoader's `--unprotect-flash` on this flash.
