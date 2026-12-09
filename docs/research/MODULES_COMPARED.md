# FPGA modules for the pod, compared (2026-11-25, CLAUDE_CODE_CHAT.md Prompt 34)

Jason: "How does the Kria K26 SOM module compare to other modules from places like Opal Kelly, at least for this
application?"

**The job:**
- 2 raw TX lanes and 2 RX lanes (the 1-bit GNSS samplers) at 3.75 Gb/s or faster, no 8b/10b;
- the GT reference clock from the pod's GPSDO-locked PLL;
- Linux on the module, so the drone carries no host computer;
- small, light and low power; in stock.

**Since Prompt 32 the line rate matters least.** CHORD, the first target, is limited by row D's filter, not by the rate
(sim/patterns_instrument/README.md). A faster rate buys about 0.5 dB a line, and room above row C's 1875 MHz top
(docs/research/LINE_RATE.md).

**Sources:**
- a research agent, 2026-11-25, with three helpers; prices at quantity 1, read that day;
- vendor PDFs in the git-ignored datasheets/modules/ (58 documents, each with a .txt);
- the K26 from docs/research/KRIA_CARRIER.md.
- **Labels:** S = stated in a cited source; I = inferred.
- **Trenz prices include 19 % VAT.**
- **The pod's port:** the Brain-1's transceiver port (Port B) is SYZYGY **TXR-2**, and so is the pod. The SYZYGY DNA
  specification forbids powering a TXR-2 pod in a TXR-4 port: pins 25-32 differ, pins 1-24 and 33-40 are the same.

## The candidates

| | module | FPGA, grade | GT, max raw rate | GT lanes / external refclks | CPU, Linux | size, mass, power | carrier | temp | price, stock (2026-11-25) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | **Opal Kelly Brain-1** (today) | XC7Z012S-1 | GTP 3.75 Gb/s (DS187) | TXR-2 port: 2 / 1 | 1 x A9; PetaLinux | 115 x 75 mm, 60 g; 4.5-18 V in | is the carrier: **the pod plugs in** | 0-70 C | Digi-Key Marketplace $439.95, 18 in stock (5 per 30 days); Opal Kelly $449.95 |
| 1 | **Trenz TE0715-05-52I33-A** | XC7Z015-2 (I grade) | GTP **6.25 Gb/s** (DS187) | 4 / **1** (MGTREFCLK0_112; AC-couple on the carrier) | 2 x A9; PetaLinux 2023.2 reference design; no PYNQ/Ubuntu found | **50 x 40 mm, 26 g, 2-3 W** | custom, **easy**: LSHM sockets, one 3.3 V rail, VCCIO switched after PGOOD | -40-85 C | EUR 339 ex VAT (EUR 403 with), **4 in stock**, 1-3 workdays. Its sibling 21C33 (XC7Z012S-1, the Brain-1's chip): EUR 320 with VAT, 17 in stock |
| 2 | **BeagleV-Fire** | PolarFire SoC MPFS025T, STD | **10.3125 Gb/s** AC-coupled RX; **3.2 Gb/s** DC-coupled (DS00004248) | SYZYGY J8 (TXR-4 pinout): 2 of its 4 / 2 | 4+1 RISC-V; **Ubuntu 24.04, Debian 13** | 86 x 55 mm, 46 g; 5 V, 3 A | a single-board computer with a SYZYGY socket. **The pod plugs in only after 4 changes** (below) | not stated | **Digi-Key $149, 218 in stock** |
| 3 | **Trenz TE0803 / TE0813** (ZU4CG/4EV-1) | Zynq US+ | GTH 12.5 Gb/s (DS925, DS891 package cap) | 4 / 1 | 4 x A53; PetaLinux 2024.2 | 52 x 76 mm; power not stated (about 5-8 W, I) | custom, **hard**: 4 dense Samtec connectors, 3.3 V up to 12 A | 0-85 C | EUR 489 ex VAT, 50 in stock (TE0803); EUR 778 with VAT, 19 in stock (TE0813) |
| 4 | **MYIR MYC-CZU4EV-V2** | ZU4EV-1 | GTH 12.5 | 4 / 1 | 4 x A53; PetaLinux **2020.1** | 60 x 52 mm | custom, easy-moderate: single 3.3 V | -40-85 C | $461 sample price; **stock and lead not stated** |
| 5 | **AMD Kria K26C** (or a KV260's SOM) | XCK26 -2LE | GTH 12.5 | 4 / 2 | 4 x A53; **Ubuntu + PYNQ** | 77 x 60 mm, 58 g + heat sink, **7.5 W typ** | custom, **hard**: sequencing, press-fit standoffs, 2 ADM6 (docs/research/KRIA_CARRIER.md) | 0-85 C Tj | K26C $419 Digi-Key / $325 AMD / $470.52 Mouser, **0 in stock anywhere checked, 26 weeks**; KV260 kit $308, 133 in stock (non-production SOM, no eMMC, 0-35 C) |
| 6 | **Enclustra Mercury XU5 / Mercury+ XU6** | ZU4EV-1 (I) / ZU4CG-1 | GTH 12.5 | 4 / 2 | 4 x A53; Yocto (meta-enclustra 2024.2) | 56 x 54 mm, 26 g | moderate: single 5-15 V, VCC_IO after PWR_GOOD. Or the off-the-shelf ST1 carrier (GTs to FMC) | -40-85 C | quote only; aggregator $864-1,277; the kit (module + ST1) $1,036 at Digi-Key, 0 in stock, 30 weeks |
| 7 | **Alinx ACU4EV / ACU5EV** | ZU4EV-1 / ZU5EV-2 (I) | GTH 12.5 | 4 / 2 | 4 x A53; Linux not stated | 80 x 60 mm | easy: single 12 V; 4 Panasonic connectors | I grade | aggregator $749 / $898 (undated); ACU5EV backordered 30-35 days at one reseller |
| 8 | ARIES M100PFS-250 | PolarFire SoC MPFS250T | 10.3125 | 4 / 2 | RISC-V; Yocto | 74 x 42 mm | easy: single 3.3 V | 0-70 C | Digi-Key Marketplace $793, 10 in stock, ships about 30 days |
| 9 | Critical Link MitySOM-A5E Mini | Agilex 5 (-6) | 17.16 Gb/s; refclk CML/HCSL only, no LVDS | 4 / 2 | 2 x A76 + 2 x A55; Yocto | 82 x 51 mm; about 8.6 W idle (I) | moderate: 3 supply groups | 0-70 / -40-85 C | module quote only; dev kit $669-749 in stock |
| 10 | Opal Kelly XEM7320 | XC7A75T-1 | GTP 3.75 | TXR-2 port: **the pod plugs in** | **none** (USB 3 to a host) | 105 x 70 mm, 47 g | is the carrier | 0-70 C | $749.95 |
| 11 | Opal Kelly XEM8305 | XCAU15P-2 | GTH 16.375 (DS931) | 12 lanes on its connectors | **none** (USB 3, FrontPanel) | 83 x 53 mm, 30 g | custom | 0-70 C | $978.95 at Digi-Key (OK list $789.95), 35 in stock |
| 12 | Opal Kelly ECM1900 + BRK1900 | ZU7 -1 | GTH 12.5 | 3 TXR-4 ports, VIO 1.2-1.8 V only | 4 x A53; PetaLinux | 112 x 83 mm | the BRK1900 carrier | | $3,196-3,496 + $500 |

**Dropped:**
- **Only PS-GTR transceivers** (no GTH):
  - Trenz TE0820/0821/0823;
  - every ZU2/ZU3 module: Alinx ACU2CG/3EG, Tria UltraZed-EG, Enclustra Mars XU3.
- **No hard CPU:** XEM8320, Enclustra KX2, Trenz TE0713/0712/0714/0741.
- **Lead time:**
  - Enclustra ZX1/ZX5: 39 weeks;
  - Tria UltraZed-EV: $1,299, 154 weeks.
- **Transceivers not reachable:** PYNQ-ZU (1 GT lane), the PolarFire Icicle and Discovery kits.
- **No refclk pins documented:** iWave's modules.
- **Too big:** the 16-GTH ZU6-ZU15 modules.

### The BeagleV-Fire's four changes (I, from its schematic and docs/INTERFACES.md)

1. **The PPS lines clash.** The pod drives its two PPS lines on S11/S13 (pins 26/28). On this board those pins are the
   SoC's MSS_SGMII_TX1 outputs. Move PPS to S4-S9, or isolate it. (That was RC2.1. RC3's pins, 2026-12-08, put the
   GPSDO's PPS on S6, pin 21, but leave F9P A's PPS on S11, pin 26, and put F9P A's SDA on S13, pin 28: the clash
   stays; docs/INTERFACES.md section 1.)
2. **VIO is fixed at 1.8 V,** with no SmartVIO; the pod asks for 3.3 V.
3. **The rev B RX muxes are DC-coupled,** which caps PolarFire receivers at 3.2 Gb/s. AC coupling is needed for 3.75 Gb/s
   and above.
4. **The gateware moves from Vivado to Libero,** on a small fabric (23k LE).

## The K26 against the rest, for this job

**Where the K26 wins:**
- the best software (Ubuntu and PYNQ, as on the KV260/KR260);
- 4 GB DDR4;
- two GT reference clocks;
- GTH to 12.5 Gb/s.

**Where it loses:**
- **Availability:** production SOMs are at 26 weeks. Only a KV260's non-production SOM is in stock.
- **Power:** 7.5 W typical, 2-3x the Brain-1 or a TE0715, and it needs a heat sink.
- **Carrier:** one of the hardest here, with power sequencing, press-fit standoffs and dense connectors.

For a drone payload whose first target does not need the rate, those weigh more.

## Ranking for this job

1. **Stay on the Brain-1.** It is in stock, needs no carrier, runs Linux, and the pod is designed for it. Prompt 32
   showed 3.75 Gb/s is enough for CHORD.
2. **If a module ever replaces it: the Trenz TE0715-05-52I33-A.**
   - It is in stock: 26 g, 2-3 W, 50 x 40 mm, -40-85 C, about EUR 340.
   - It is the Brain-1's GTP family at the -2 grade, so 6.25 Gb/s, and the gateware ports with little change (I).
   - **6 Gb/s is exactly where the pod's clock parts still work as they are** (LMX2572 to 6.4 GHz, ADCLK944 to 6.2 GHz).
   - Its carrier is easy: one 3.3 V rail. It could be the pod board itself, with the module on it and no SYZYGY
     connector, if a one-board payload is ever wanted.
3. **The BeagleV-Fire as a $149 experiment** (in stock).
   - Ubuntu, 46 g, and a SYZYGY socket whose lanes and reference clock line up with the pod's.
   - It needs the four changes above, three of them on the pod. It would test 5-10 Gb/s and an open RISC-V Linux
     cheaply.
   - Not a drop-in.
4. **Trenz TE0803/0813 (ZU4):** the only Zynq UltraScale+ GTH modules confirmed in stock, at the cost of a hard carrier.
5. **MYIR CZU4EV:** small and cheap, with an easy carrier, but stock is unconfirmed and its BSP is 2020.1.
6. **Kria K26.** See above.
7. **The rest:**
   - Enclustra XU5/XU6: best documented, but quote-only, and the kit is at 30 weeks.
   - ARIES M100PFS, Alinx ACU4EV and the MitySOM-A5E: fallbacks.
   - XEM7320 and XEM8305: no processor.
   - ECM1900: too dear, and its VIO is wrong for the pod.

**Only two take the pod unchanged:** the Brain-1 (Port B) and the XEM7320 (Port C, TXR-2, no CPU). The TXR-4 ports on the
BeagleV-Fire, XEM8320 and BRK1900 are not allowed by the specification.

## The BeagleV-Fire in detail (2026-11-25, Prompt 35)

### Where its transceivers come out

From its schematic, BEAGLEV FIRE_REV A_231009, pages 12 and 17, in datasheets/modules/beaglev-fire_schematic.pdf. The
MPFS025T has one quad, XCVR_0, with lanes 0-3:

| lane / clock | goes to | for the pod |
|---|---|---|
| lane 0 (XCVR_0_TX0/RX0) | the **M.2 Key E** slot, as PCIe x1 (M2_PET0/PER0) | not available |
| **lane 2** | **J8 pins 5/7 (RX) and 6/8 (TX)** | the pod's lane 0 (TX0/RX0), the same pins as on the Brain-1 |
| **lane 3** | **J8 pins 9/11 (RX) and 10/12 (TX)** | the pod's lane 1 |
| lane 1 | J8 pins 29/31 (RX) and 30/32 (TX): TXR-4's second lane pair | a spare: a third channel or a loopback |
| refclk 0A | an on-board 100 MHz generator (U38, from 25 MHz), shared with the M.2 slot | |
| **refclk 0B** | **J8 pins 13/15** (SYZYGY REFCLK) | the pod's GT reference, as now |
| refclk 0C | J8 pins 33/35 (SYZYGY P2C_CLK) | the pod's P2C_CLK lands on a transceiver refclk input here, not a fabric pin |
| C2P_CLK | J8 pins 34/36 (fabric HSIO13) | not used by the pod |

**The rest of J8:**
- Pins 1/3 are I2C, pin 39 is VIO fixed at 1.8 V, and pin 40 is 3.3 V.
- Ten fabric HSIO lines are on pins 14-24.
- Pins 25-28 are the SoC's MSS SGMII1 (RX on 25/27, TX on 26/28).
- The schematic notes that lanes 2-3 with refclk 0B can be configured as PCIe x2.
- J8 is a Samtec **QSH-020-01-F-D-DP-A**, the TXR-4 carrier part.

**Rates.** The PolarFire SoC data sheet (DS00004248, STD grade) gives:
- 10.3125 Gb/s with AC-coupled receivers;
- 3.2 Gb/s DC-coupled;
- refclks of 20-400 MHz.

BeagleBoard's gateware page says "up to three transceivers capable of 12.7 Gbps", the family's top grade. A forum
thread posts SYZYGY eye diagrams at 5 Gb/s (not checked here).

### Where a redesigned pod would plug in

- **J8 is on the board's back,** at the lower right, beside the microSD slot (BeagleBoard's design docs, "board back
  components").
- **So the pod would sit under the Fire,** parallel to it, with its QTH-020 facing up. The Fire is 86 x 55 mm; the pod is
  80 x 155.5 mm.
- **Natural layout:** the pod is the base board and the Fire is a computer stacked on it. The Fire's cape headers stay
  free on top.
- **Placement:**
  - A forum thread gives J8 at X 66.37, Y 15.52 mm from the lower-left mounting post (unconfirmed).
  - It reports that the Fire's mounting holes do not match the SYZYGY template, so the pod needs its own standoffs.
  - The silkscreen may say J19 where the schematic says J8.
- **What a redesigned pod would change** (it would become a TXR-4 pod; the SYZYGY spec forbids a TXR-2 pod in a TXR-4
  port):
  1. **PPS:** the lines on pins 26/28, which are the SoC's SGMII outputs (RC2.1: both PPS lines; RC3: F9P A's PPS
     and SDA), move onto the HSIO pins 14-24.
  2. **VIO is 1.8 V.** The S-line translators already take VIO as their carrier side; the pMCU's DNA must accept
     1.8 V.
  3. **AC-couple the receive lanes.** The rev B RX muxes are DC-coupled, which would cap PolarFire at 3.2 Gb/s.
  4. **P2C_CLK** goes to a transceiver reference input here; that is fine with its existing AC coupling.
  5. **Power:** the Fire takes 5 V, 3 A, for itself and its port. The pod's heaters alone want up to 7.2 W, so the pod
     should take the drone's supply and power the Fire, not the other way round (I).
  6. **Lane 1** on pins 29-32 could carry a third output or a dedicated loopback.

### How open Libero is

- **Libero SoC is proprietary and closed.**
  - The free **Silver** licence is registered at Microchip Direct, lasts one year and is renewed each year.
  - It covers a subset of devices. BeagleBoard says a free Silver licence is what the Fire's gateware needs; the exact
    MPFS025T entry on Microchip's device table was not confirmed.
  - Synthesis is Synopsys Synplify Pro and simulation Siemens QuestaSim/ModelSim, both bundled and both proprietary.
  - Microchip's licensing page; developerhelp.microchip.com "Installing and Licensing Libero SoC";
    docs.beagleboard.org (BeagleV-Fire).
- **No open bitstream flow for PolarFire was found:** no Yosys/nextpnr backend, no documented bitstream (searched
  2026-11-25). Compare Project Trellis for the ECP5, Apicula for Gowin, and Project X-Ray for 7-series.
- **What is open:**
  - the BeagleV-Fire's gateware sources and build scripts (git.beagleboard.org), though they call Libero;
  - the RISC-V side: the Hart Software Services, U-Boot, Linux, and the Ubuntu and Debian images.
  - The Fire can load new gateware from its own Linux.
- **The same as Vivado.** AMD Vivado's free edition (for the Brain-1's XC7Z012S and the K26) is also proprietary.
- **Of the platforms in this project, only the ECP5 has a fully open flow** (docs/research/ECP5_TRANSCEIVERS.md), and
  even there the SerDes at 3.75-5 Gb/s is unproven in it.
