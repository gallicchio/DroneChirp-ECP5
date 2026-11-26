# SYZYGY TXR facts for DroneChirp-TXR

Research date: 2026-11-22. Every pin assignment and number below is quoted from a primary
document, or comes from a vendor file or tool output named next to it. Text in "quotes" or in
code blocks is the source's own wording. Anything I could not confirm from a primary source is
marked **UNCONFIRMED**. Nothing here is guessed.

Local copies (the `datasheets/` folder is not committed):

| What | Local file | Origin |
|---|---|---|
| SYZYGY Specification V1.1.1 (2023-06-25 revision) | `datasheets/Syzygy-Specification-V1p1p1.pdf` (+ `.txt`) | <https://syzygyfpga.io/wp-content/uploads/2023/09/Syzygy-Specification-V1p1p1.pdf> |
| SYZYGY DNA Specification V1.1 | `datasheets/Syzygy-DNA-Specification-V1p1.pdf` (+ `.txt`) | <https://syzygyfpga.io/wp-content/uploads/2020/05/Syzygy-DNA-Specification-V1p1.pdf> |
| SYZYGY License Agreement | `datasheets/20170620-SYZYGYLicenseAgreement.pdf` | syzygyfpga.io/specification |
| Brain-1 pin list (parsed to CSV) | `datasheets/opalkelly/SYZYGY-Brain-1_pins.csv` | <https://pins.opalkelly.com/pin_list/SYZYGY-Brain-1> |
| SYZYGY GitHub repos (avr-dna-fw, syzygy-tools, pcb-templates, brain-tools) | `datasheets/syzygy-github/` (commit hashes in `CLONED_COMMITS.txt`; `.git` removed) | <https://github.com/SYZYGYfpga> |
| UG482 v1.9 (2016-12-19), 7 Series GTP Transceivers | `datasheets/xilinx/ug482_7Series_GTP_Transceivers.pdf` (+ `.txt`) | docs.amd.com |
| DS187 v1.21 (2020-12-01), Zynq-7000 (incl. Z-7012S) DC/AC | `datasheets/xilinx/ds187-XC7Z010-XC7Z020-Data-Sheet.pdf` (+ `.txt`) | docs.amd.com |
| Aaronia BicoLOG datasheets (2014, 2022, 2023 V6.0; BicoLOG X) | `datasheets/aaronia/` | Distributor-hosted Aaronia PDFs (aaronia.com returned 403) |

Licensing note: the SYZYGY spec says it is "proprietary to Opal Kelly" and may be used only under
the Specification License (the click-through agreement on syzygyfpga.io). That agreement requires,
among other things, that a product "must fully comply with all attributes of the SYZYGY
Specification except those explicitly labeled 'optional'", that "Carriers and Peripherals must
include a completed copy of the corresponding 'Compatibility Table'", and that the term
"SYZYGY™ Compatible" appear in the product and its documentation. This file quotes excerpts
for internal design use; keep that in mind if the repo is ever made public.

---

## 0. Short answers

| Question | Answer | Source |
|---|---|---|
| TXR connector, carrier side | "Samtec QSH-020-01-F-D-DP-A" | Spec Table 7 |
| TXR connector, pod side | "Samtec QTH-020-01-F-D-DP-A" | Spec Table 7 |
| Mated height | "The nominal mated height for an SYZYGY system is 5.00 mm." | Spec 3.1 |
| Lanes on TXR-2 | 2 TX + 2 RX pairs ("4 transceiver pairs"), one REFCLK pair | Spec 1.2, Table 4 |
| REFCLK direction | "P2C" (pod drives it to the carrier) | Spec Table 6 |
| Power rails | +5 V (pin 2), +3.3 V (pin 40), VIO (pin 39). **There is no 12 V rail** in the spec. | Spec Tables 4, 6, 9 |
| Current limit | "2 A max current draw per port" for each of 5 V, 3.3 V and VIO | Spec Table 9 |
| Ground | Only the "center ground spine"; none of pins 1 to 40 is ground | Spec 2 |
| AC coupling | "Carriers must not include AC-coupling on transceiver lines ... Peripherals shall provide AC-coupling, as appropriate." | Spec 2.5 |
| pMCU | "The recommended pMCU is the Atmel ATtiny44A" | Spec 5 |
| Reference DNA firmware | <https://github.com/SYZYGYfpga/avr-dna-fw>, "designed to be run on an Atmel ATTiny 44a microcontroller" | repo README |
| Brain-1 TXR port | Port B, "Transceiver (TXR)", "not compatible with **TXR4** peripherals" | Brain-1 docs |
| Brain-1 lanes | 2: Port B TX0/RX0 = GTP quad 112 channel 0 (`GTPE2_CHANNEL_X0Y0`), TX1/RX1 = channel 1 (`X0Y1`) | Pin list + BSDL + Vivado |
| Brain-1 REFCLK | Port B pins 13/15 go to U9/V9 = `MGTREFCLK0P_112`/`MGTREFCLK0N_112` | Pin list + BSDL |
| Brain-1 GTP oscillator | None documented. The only oscillator is 50 MHz on PS_CLK (F16), "only directly available to the PS". MGTREFCLK1 (U5/V5) wiring **UNCONFIRMED** (not in pin list) | Brain-1 docs |
| Brain-1 Port B VIO | Programmable, "1.2V to 3.3V", shared with Ports C and D (SmartVIO group 2) | Brain-1 docs |
| Single-ended pins on Brain-1 Port B | S0 to S17, all 18 connected, FPGA bank 34; plus P2C_CLK (SRCC pair) and C2P_CLK | Pin list + Vivado |
| Brain-1 GTP speed | XC7Z012S-1: "Maximum GTP transceiver data rate" 3.75 Gb/s at speed grade -1 | DS187 Table 87 |
| GTP TX PI PPM controller | Exists (TXPIPPMEN, TXPIPPMSEL, TXPIPPMSTEPSIZE[4:0], ...). Step size in UI and range: **UNCONFIRMED** (UG482 gives only "128 values") | UG482 p.111-113 |
| GTP refclk level | "VIDIFF Differential peak-to-peak input voltage 350 – 2000 mV"; "Required external AC coupling capacitor 100 nF" | DS187 Table 86 |
| GTP refclk jitter spec | **Not stated** in DS187 v1.21 or UG482 v1.9 for GTP | searched both |
| BicoLOG 30100 | "30 MHz – 1 GHz", "SMA (f) or N with adapter", "Max. Transmission Power 5 W AM (100 MHz)", 350 g, 350 x 160 x 140 mm. VSWR **UNCONFIRMED** (not published) | Aaronia datasheet V6.0 (2023) |

---

## 1. SYZYGY specification (V1.1.1) and DNA specification (V1.1)

### 1.1 Variants and features

Revision history (spec): "2019-07-15 1.1 Added TXR-4 transceiver peripheral specification.
TXR transceiver peripheral of the original 1.0 version has been renamed TXR-2."

Spec 1.2, verbatim:

```
Transceiver SYZYGY features:
  •   40-pin 0.5mm Samtec connector
  •   5V, 3.3V fixed voltages
  •   Programmable VIO supply
  •   MCU for peripheral personality and VIO setting
  •   18 additional single-ended signals
  •   Dedicated clock inputs / outputs
  •   TXR-2 ports have 4 transceiver pairs and reference clock for high-performance I/O
  •   TXR-4 ports have 8 transceiver pairs and reference clock for high-performance I/O
```

Spec 1.4.3: "A transceiver pod supports single-ended and differential transceiver I/O over a
40-pin connector with 0.5-mm pitch and differential pair spacing (every third pin position
unused). The width of a transceiver pod is 50 mm."

Spec 1.4.3: "A pod must include an MCU with non-volatile storage used for storing a set of
parameters which describe the pod's functionality and VIO requirements."

### 1.2 Connector part numbers (Spec Table 7, verbatim)

```
Device               Connector Part Number                  Description
Transceiver Pod      Samtec QTH-020-01-F-D-DP-A             High-speed ground plane header terminal,
                                                            40-pin, 0.5-mm pitch, differential pair spacing
Transceiver Port     Samtec QSH-020-01-F-D-DP-A             High-speed ground plane header socket, 40-pin,
                                                            0.5-mm pitch, differential pair spacing
```

Spec 3.1: "Transceiver pods and ports use a Samtec 40-pin QTH-DP/QSH-DP mating connector pair.
The QTH-DP/QSH-DP series has a 0.5-mm pitch." / "The QSE and QSH connectors (carrier-side) have
only one option for height. The QTE and QTH connectors (pod-side) are available in several
different heights ... The nominal mated height for an SYZYGY system is 5.00 mm." / "it is
recommend that carrier and peripheral vendors use the non-latching versions for broadest
compatibility." / "All ports and pods have the option for screw-down retention using the mounting
holes on either side of the connector."

Cable (Spec Table 8): "Transceiver  Samtec HQDP-020-xx.xx-TBL-STL-1-B  0.5-mm pitch, 40-pin,
bottom-side terminal connector (to carrier), top-side socket connector (to pod), pin 1 wired to
pin 1, screw mount on both ends". Derating (Tables 10, 11): "HQDP 400 mA per pin"; "HQDP (10”)
9.50 GHz / 19.00 Gbps".

### 1.3 Pin numbering and orientation

Spec 2: "Standard and transceiver pods both use dual-row connectors with 40 total pin positions
(20 per side) plus a center ground spine (not shown in the tables)." / "All mentions of transmit
(TX) and receive (RX) are relative to the host (i.e. carrier)."

Figure 2 (top-down view, carrier above, pod below): pins 2 ... 40 on the row toward the carrier,
pins 1 ... 39 on the row toward the pod, pin 1 and 2 at the left.

I/O population rule 1 (applies to TXR): "On standard and transceiver ports, I/O must be filled
along the connector in order of pin number. In other words, lower ordinal pin numbers must be
connected before higher ordinal pin numbers."

### 1.4 TXR-2 pinout (Spec Table 4, verbatim)

Spec 2.3: "A transceiver port is required to connect all transceiver lanes. Single-ended I/O may
be partially-populated according to the I/O Population Rules above."

```
Table 4: TXR-2 Transceiver pod / port pinout
 Pin Num           Signal Name                             Pin Num           Signal Name
 1                 SCL                                     2                 +5V
 3                 SDA                                     4                 R_GA
 5                 RX0P                                    6                 TX0P
 7                 RX0N                                    8                 TX0N
 9                 RX1P                                    10                TX1P
 11                RX1N                                    12                TX1N
 13                REFCLKP                                 14                S0
 15                REFCLKN                                 16                S1
 17                S2                                      18                S3
 19                S4                                      20                S5
 21                S6                                      22                S7
 23                S8                                      24                S9
 25                S10                                     26                S11
 27                S12                                     28                S13
 29                S14                                     30                S15
 31                S16                                     32                S17
 33                P2C_CLKP                                34                C2P_CLKP
 35                P2C_CLKN                                36                C2P_CLKN
 37                RSVD                                    38                RSVD
 39                VIO1                                    40                +3.3V
```

(The Opal Kelly KiCad library symbol `SYZYGY_TXR-2` in `pcb-templates/KiCAD/lib/SYZYGY.lib`
matches this table, and adds pin "0" = GND for the ground spine.)

### 1.5 TXR-4 pinout (Spec Table 5): the only differences from TXR-2

Pins 1 to 24 and 33 to 40 are identical to TXR-2. Pins 25 to 32, verbatim:

```
 25                RX3P                                    26                TX3P
 27                RX3N                                    28                TX3N
 29                RX2P                                    30                TX2P
 31                RX2N                                    32                TX2N
```

So TXR-4 has 4 TX + 4 RX pairs and only S0 to S9 single-ended; TXR-2 has 2 TX + 2 RX pairs and
S0 to S17. The DNA carries a flag for this (section 1.10): "IS _ TXR4 - Set to `1` to indicate that
the peripheral is TXR4 peripheral." The DNA spec says power "must not be applied" if "the
peripheral is incompatible with the port it is plugged into (for example, if a TXR2 peripheral is
connected to a TXR4 port)." The `syzygy-tools` solver enforces it:
`if ((ports[i].port_attr ^ ports[i].attr) & SZG_ATTR_TXR4) { return -1; }`.

### 1.6 Signal descriptions (Spec Table 6, verbatim) and directions

```
Table 6: Transceiver pod / port signal descriptions
 Signal Name               Direction      Description
 5V                        C2P            Fixed 5-V supply, provided by carrier
 3.3V                      C2P            Fixed 3.3-V supply, provided by carrier
 VIO                       C2P            I/O supply, provided by carrier
 SCL                       C2P            I2C clock for SYZYGY DNA
 SDA                       C2P            I2C data for SYZYGY DNA
 R_GA                      C2P            Geographical address resistor. See Section 5, "SmartVIO"
                                          R_GA is a pulldown to ground on the carrier. The value of R_GA is
                                          unique to each port. On the pod, this line is connected to a pullup
                                          resistor. The resulting voltage, measuring using an ADC channel on
                                          the MCU, is used to determine the pod's geographical address on the
                                          carrier (i.e. I2C address).
 RX[3:0]{P|N}              P2C            Transceiver RX pair. These signals must connect to transceiver-capa-
                                          ble pins on the host.
                                          Peripherals should connect unused pins to ground.
 TX[3:0]{P|N}              C2P            Transceiver TX pair. These signals must connect to transceiver-capa-
                                          ble pins on the host.
                                          Peripherals should leave these pins unconnected if not used.
 REFCLK{P|N}               P2C            Transceiver reference clock
 S[17:0]                   BIDIR          Single-ended I/O
 P2C_CLK{P|N}              P2C            Differential clock pair provided by pod to carrier. Where possible, these
                                          signals should connect to a dedicated clock input on the host.
 C2P_CLK{P|N}              C2P            Differential clock pair provided by carrier to pod
 RSVD                      -              Reserved for future use
```

Definitions (Spec Table 1): "P2C  Denotes the directionality of a clock or data signal which
originates at the pod and terminates at the carrier." / "C2P ... originates at the carrier and
terminates at the pod."

Note: Table 6 lists SDA as "C2P" for transceiver ports; the standard-port Table 3 lists SDA as
"BIDIR". (I2C data is bidirectional in practice; the TXR table entry looks like an error in the
spec.)

Output gating (Spec 2.5, verbatim): "A pod shall not output any signals to the carrier until the
VIO supply has been enabled. All pod outputs (including single-ended, differential, clock, and
transceiver) must remain at 0 V or in a high-impedance state until VIO has reached a "good" state
as determined by the pod. The MCU may be used for the purpose of detecting VIO and gating device
outputs or power supplies appropriately to prevent driving outputs into the carrier before VIO is
available."

AC coupling (Spec 2.5, verbatim): "Carriers must not include AC-coupling on transceiver lines to
ensure compatibility with multiple standards. Peripherals shall provide AC-coupling, as
appropriate."

### 1.7 Power (Spec Table 9 and 4.2, verbatim)

```
 5V supply voltage        +5.0 VDC ±10%                             This supply is required, provided by the
                                                                    carrier to the pods.
 5V supply current        2 A max current draw per port;            Max pod current draw is limited by the max
                          No requirement for minimum current        pin current supported by the Samtec mez-
                          provided by carrier.                      zanine connector (2 A per pin).
 3.3V supply voltage      +3.3 VDC ±5%                              This supply is required, provided by the
                                                                    carrier to pods.
 3.3V supply current      2 A max current draw per port;            Max pod current draw is limited by the 2A
                          No requirement for min/max current        pin current limit of the Samtec connector.
                          draw provided by carrier.
 VIO supply voltage       Adjustable in 10 mV steps. No require-    It is recommended that carriers support a
                          ment for min/max range.                   VIO range of at least 1.2V - 3.3V.
                          ±5% for all voltages
 VIO supply current       2 A max current draw per port;
```

Spec 4.2: "An SYZYGY system includes three separate power supply domains: 5V, 3.3V, and VIO.
All supply voltages are generated on the carrier and provided to the pods. There are no
requirements for minimum current provided by any supply. ... A pod is permitted to draw a maximum
of 2 A from any power supply voltage."

There is no 12 V rail anywhere in the SYZYGY spec; each rail is on exactly one connector pin
(pin 2 = +5V, pin 40 = +3.3V, pin 39 = VIO).

Sequencing (Spec 4.3, verbatim):

```
1. 5V supply is enabled.
2. 3.3V supply is enabled at the same time as 5V or any time after (no timing requirement).
3. After 3.3V is within required regulation, the SmartVIO controller waits at least 100 ms and then queries all
   connected pods for personality information.
4. After all pods have been queried, the SmartVIO controller configures and enables the VIO supply (no tim-
   ing requirement).
```

"If a pod requires a specific power supply sequence that cannot be guaranteed by the sequence
above, the pod must include the appropriate circuitry for gating and enabling supplies as
required. The MCU may be used for this purpose."

Opal Kelly SmartVIO design guide: "The SYZYGY connectors are not designed for hot insertion."

### 1.8 Pod mechanical outline

Spec 3 (verbatim): "A pod board nominally overlaps the edge of the carrier board by 10 mm." /
"A standard pod board has a width of 45 mm, and a transceiver pod board has a width of 50 mm. The
recommended length for standard and transceiver pods is 70 mm, but a pod may be sized according
to the board area needed for the pod design." / "The mezzanine connector must be placed centered
between the two required mounting holes. These two mounting holes must be positioned as indicated
in order to accommodate a compatible Samtec cable." / "The four mounting holes shown outside the
carrier PCB area are optional, but it is recommended that all pods include the two mounting holes
at the end of the board opposite the mezzanine connector. ... Recommended hole locations are shown,
but there are no restrictions on quantity, location, or size."

Spec 1.4.3: "Mechanically, each pod type has a defined width, but there is no requirement for the
length of a pod or its standoff height when mounted directly to a carrier board."

Figure 6, "Transceiver Pod Dimensions" (top-down view; "the connector is mounted on the bottom
side of the pod PCB"; "All dimensions in millimeters"). Dimensions as printed in the figure
(read from the rendered drawing):

| Feature | Value printed in Figure 6 | Reference |
|---|---|---|
| Pod width | 50.00 | |
| Pod length | 70.00 (recommended only) | |
| Required mounting holes | "Mounting hole ∅3.2 (2 places)" at 6.09 and 43.91 from the left pod edge, 7.00 from the connector-end pod edge | |
| "Pin 1" marker | 15.76 from left pod edge, 9.03 from connector-end pod edge | see note below |
| Connector-end pod edge to "Carrier PCB edge" | 12.00 | |
| Optional holes | 5.00 from left edge, 45.00 from left edge (i.e. 40 apart); first row 17.00 from connector-end edge; last row 5.00 from far edge | |

Figure 5, "Transceiver Port Dimensions (Carrier)": holes at 6.09 and 43.91 from the pod's left
edge and 5.00 from the carrier PCB edge; "Pin 1" marker at 14.93 from the pod's left edge and 7.67
from the carrier PCB edge; pod outline 12.00 inside the carrier edge.

Discrepancy: the text says the pod "nominally overlaps the edge of the carrier board by 10 mm",
but Figures 5 and 6 (and the KiCad template below) put the connector-end pod edge 12.00 mm inside
the carrier edge.

Opal Kelly KiCad template (`pcb-templates/KiCAD/SZG-TEMPLATE-TXR/SZG-TEMPLATE-TXR.kicad_pcb`,
KiCad 6 format, 4 layers, 1.6 mm) agrees with Figure 6 to 0.01 mm. Numbers read from the file
(board edge 117.4..167.4 x 58.8..128.8):

- Board 50.0 x 70.0 mm.
- Required holes `MountingHole_3.2mm_M3_6.5mm_Pad_TopBottom` at (6.09, 7.00) and (43.91, 7.00)
  from the left and connector-end edges; optional holes at (5.0, 17.0), (45.0, 17.0), (5.0, 65.0),
  (45.0, 65.0).
- Connector `SYZYGY:QTH-020-01-F-D-DP-A` on **B.Cu**, origin at (25.00, 7.01). Its two NPTH
  alignment holes (∅1.02) sit at (15.76, 9.04) and (34.24, 9.04), so the "Pin 1" marker in Figure 6
  (15.76, 9.03) is the pin-1-end alignment hole, not pad 1.
- Derived from the template (not stated in the spec): pad 1 centre at (17.75, 10.10), pad 39 at
  (31.75, 10.10), pad 2 at (17.75, 3.92). Odd pins are on the row nearer the carrier edge, which
  matches Figure 2. Pads are 0.3 x 1.45 mm; the ground spine is 4 SMD pads named "0" on the
  connector centre line; two plated hold-down holes "MH" (∅0.8 drill) at x = ±10.845.
- The template schematic: U1 "ATTINY44A-MU" (footprint named `QFN-24-4x4mm`), R1 "10K" from +3V3
  to R_GA, C2 "0.1uF DNP" on R_GA, R2 "10K" pull-up on MCU_RESET_B, C1 "0.1uF" decoupling,
  Tag-Connect `TC2030-IDC` programming footprint, labels for all TXR-4 signals.

Double-wide (Spec 3.6, for reference): "This is equivalent to a connector spacing of 47 mm for
standard pods and 52 mm for transceiver pods."

### 1.9 DNA: pMCU, address, protocol

Spec 5 (verbatim): "The I2C address of each pod is determined by a resistor divider formed
between the carrier and the pod. A pulldown resistor R_GA is connected to each port on the carrier.
Each port uses a unique resistor value. On the pod, a 10-kΩ pullup resistor is connected from
R_GA to +3.3V. The R_GA net is connected to one of the pMCU ADC input pins, and the resulting
voltage is used to determine the I2C address of the pod. ... Resistor tolerance should be 1% or
better." / "The recommended pMCU is the Atmel ATtiny44A, an 8-bit RISC-based device with 4 KB of
program memory and 256 bytes of data EEPROM." / "The I2C bus interfaces to the pods using 3.3V
logic. Pull-up resistors for the SDA and SCL signals must be present on the carrier." / "All pods
connected to a carrier share a common I2C bus."

DNA spec Table 1 (verbatim):

```
 Rga Resistor (kΩ)      Nominal Rga Voltage     I2C Address (7-bit)     I2C Address (8-bit)
 210                    3.147                   0x30                    0b0110_000X
 84.5                   2.944                   0x31                    0b0110_001X
 49.9                   2.740                   0x32                    0b0110_010X
 34.0                   2.548                   0x33                    0b0110_011X
 24.9                   2.341                   0x34                    0b0110_100X
 18.7                   2.135                   0x35                    0b0110_101X
 14.3                   1.926                   0x36                    0b0110_110X
 11.3                   1.734                   0x37                    0b0110_111X
 8.87                   1.535                   0x38                    0b0111_000X
 6.98                   1.341                   0x39                    0b0111_001X
 5.36                   1.137                   0x3A                    0b0111_010X
 4.02                   0.933                   0x3B                    0b0111_011X
 2.94                   0.738                   0x3C                    0b0111_100X
 2.00                   0.541                   0x3D                    0b0111_101X
 1.18                   0.342                   0x3E                    0b0111_110X
 0.487                  0.153                   0x3F                    0b0111_111X
```

"It is recommended that the pMCU accept any reading within 75 mV as a valid reading for the
geographical address."

Protocol (DNA spec 2.2): sub-address is two bytes, "high byte first then low byte"; "Any number
from 1 to 32 consecutive bytes may be read in a single transaction." Writes are optional: "Write
operation to the pMCU is not specifically required by this specification".

Memory map (DNA spec Table 2): "0x0000 - 0x7FFF pMCU firmware registers", "0x8000 - 0x8FFF DNA
EEPROM contents", "0x9000 - 0xFFFF Reserved". Firmware registers (Table 3): FW major 0x0000, FW
minor 0x0001, DNA major 0x0002, DNA minor 0x0003, EEPROM size high 0x0004, low 0x0005.

DNA layout (DNA spec Table 4, verbatim, offsets from 0x8000, little-endian except the CRC):

```
DNA full data length (bytes)                 uint16     0
DNA header length (bytes)                    uint16     2
SYZYGY DNA major version                     uint8      4
SYZYGY DNA minor version                     uint8      5
Required SYZYGY DNA major version            uint8      6
Required SYZYGY DNA minor version            uint8      7
Maximum operating 5V load (mA)               uint16     8
Maximum operating 3.3V load (mA)             uint16     10
Maximum VIO load (mA)                        uint16     12
Attribute flags                              uint16     14    [0]=IS_LVDS
                                                              [1]=IS_DOUBLEWIDE
                                                              [2]=IS_TXR4
Minimum operating VIO (10 mV steps)          uint16     16    VIO Range 1
Maximum operating VIO (10 mV steps)          uint16     18
  ... VIO Range 2, 3, 4 at 20..30 ...
Manufacturer name length                     uint8      32
Product name length                          uint8      33
Product model / Part number length           uint8      34
Product version / revision length            uint8      35
Serial number length                         uint8      36
RESERVED                                     uint8      37
CRC-16 (most significant byte)               uint8      38
CRC-16 (least significant byte)              uint8      39
                                      END DATA HEADER
Manufacturer name                            string     40
```

CRC: "x16 + x12 + x5 + 1", "initializing the CRC register with 0xFFFF and data is shifted in
most-significant bit first" (CRC-16/CCITT-FALSE; C source in DNA spec Figure 4). It covers the
header only.

When the carrier must keep VIO off (DNA spec 3.2.2, verbatim): "Power shall be applied to the VIO
group only when an acceptable Smart VIO solution has been found. Power must not be applied if any
of the following conditions are true: • The "required SYZYGY DNA major version" and "required
SYZYGY DNA minor version" together do not satisfy the carrier's SYZYGY DNA version support. • The
peripheral is incompatible with the port it is plugged into (for example, if a TXR2 peripheral is
connected to a TXR4 port). • The solver cannot find a suitable VIO voltages that satisfies at least
one range for each of the peripherals."

### 1.10 What a carrier does when the pod has no DNA

The spec does not say. The Opal Kelly SmartVIO design guide (as summarised by the fetch) does not
address it either. The Brain-1's actual behaviour, from its controller source
(`brain-tools/src/smartvio-brain.cpp`, the Brain-1 SmartVIO application):

- A port whose pMCU does not ACK is skipped:
  `if (i2cDetect(i2c_file, svio.ports[i].i2c_addr) != 0) { // Device is not present continue; }`
- Each VIO group also contains an always-present "FPGA" entry with range `{120, 330}`.
- The solver (`szgSolveSmartVIOGroup`) "selects the first one found" and returns the lowest
  voltage (`fmin`) of the intersection.
- So with no DNA on Port B, VIO2 is set by whatever pods are on Ports C/D, or to **1.20 V** if
  there are none. This matches the user's own Brain-1 log in `Brain-1_Jason/README.md`:
  `smartvio -j` printed `"vio":[120,330]` with an empty Port A (VIO1 = 1.20 V) and the
  SZG-DUALSFP on Port B (VIO2 = 3.30 V).
- The boot script `syzygy_smartvio.sh` enables both VIO rails if `smartvio -r` succeeds, otherwise
  prints "SmartVIO Failed, keeping VIO rails off". Its comment: "leave 3.3V as-is since it should
  always be on".
- A missing pMCU therefore does **not** block power on the Brain-1, but VIO2 will default low.
  The pod must not depend on VIO for anything critical unless it carries DNA asking for it.

### 1.11 Reference DNA firmware and tools

- Firmware: <https://github.com/SYZYGYfpga/avr-dna-fw> (commit e9c001d, 2022-08-12). README:
  "The firmware is designed to be run on an Atmel ATTiny 44a microcontroller, though it may be
  adaptable to other Atmel microcontrollers." / "Able to store up to 1KiB of DNA data" /
  "Configurable power supply sequencing for peripherals".
- Default MCU pinout (README, verbatim): "PA0 R_GA", "PA1 Sequencer Analog Input 1", "PA2
  Sequencer Analog Input 2", "PA3 Sequencer Analog Input 3", "PA4 I2C SCL", "PA5 Reserved for
  programming", "PA6 I2C SDA", "PA7 Unused", "PB0 Sequencer Enable Output 1", "PB1 Sequencer
  Enable Output 2", "PB2 Sequencer Enable Output 3", "PB3 Reserved for programming", "VCC 3.3V".
  `board_specific.h`: `#define F_CPU 8000000`.
- Fuses (README, verbatim): "`EXTENDED` `0xFE` `SELFPRGEN` - Enabled (allows use of the Flash
  memory for DNA)", "`HIGH` `0xDD` `CKDIV8` - Disabled", "`LOW` `0xE2` `BODLEVEL` - Set Brown-out
  detection at VCC=2.7V".
- Sequencer: config at sub-address 0x9000 to 0x9008; "Threshold values represent an 8-bit ADC value
  ... each increment of the threshold represents an increment of 12mV"; delays up to 2.5 s.
- Build: CMake + avr-gcc, `make flash` via avrdude (default programmer `avrispmkII`).
- Programming warning (README, verbatim): "It is highly recommended to disconnect a pod from the
  SYZYGY port and supply external 3.3V power while programming pMCU firmware/DNA." (The ATtiny44A
  shares SCK/MOSI with SCL/SDA.)
- Opal Kelly design guide: "recommends including a Tag-Connect pogo-pin style programming header"
  (TC2030-IDC footprint).
- DNA tools and JSONs: <https://github.com/SYZYGYfpga/syzygy-tools> (commit 1a646e8, 2024-07-22).
  `dna-tools/` makes DNA blobs from JSON; `pod-fw/avr-dna-fw-main.hex` is a prebuilt firmware
  ("Can be used for any generic SYZYGY peripherals").

---

## 2. Brain-1 (XC7Z012S-1CLG485C)

### 2.1 Port types (docs.opalkelly.com/syzygy-brain-1/syzygy-ports/)

```
| PORT | SYZYGY TYPE       | SMARTVIO GROUP |
| A    | Standard          | 1 |
| B    | Transceiver (TXR) | 2 |
| C    | Standard          | 2 |
| D    | Standard          | 2 |
```

"The SYZYGY Brain-1 has a **TXR** transceiver SYZYGY port, and is not compatible with **TXR4**
peripherals". Specifications page: "The Brain-1 has three SYZYGY standard ports and one SYZYGY
transceiver port." / "All port connectors are on the top side of the PCB."

Port B compatibility table (verbatim):

```
| Port Type                 | Transceiver (TXR), Single-Width |
| Total 5V Supply Current   | 2.5 A (Shared with USB +5V Output) |
| Total 3.3V Supply Current | 2 A |
| VIO Supply Voltage Range  | 1.2V to 3.3V |
| Total VIO Supply Current  | 4 A (VIO Group 2) |
| Port Group                | Group 2: B, C, D |
| I/O Count                 | 18 total |
| Length                    | Standard: 1259 – 1828 mils (31.98 – 46.42 mm) / XCVR: 1119 – 1238 mils (28.41 – 31.44 mm) / XCVR DP: ≤10 mils |
```

Ports A, C and D show the same "2.5 A (Shared with USB +5V Output)" and "2 A" figures. Whether the
2 A of 3.3 V is per port or one shared budget: **UNCONFIRMED**. In any case the SYZYGY limit of
2 A per rail per pod applies.

Other specs: FPGA "XC7Z012S-1CLG485C"; "DC Input +4.5 ... +18 VDC"; "Operating Temperature 0 ...
+70 ºC"; "Weight 60.35 grams"; "The Brain-1 PCB is 115mm x 75mm with four mounting holes (M2
metric screws)". How the 5 V and 3.3 V port rails are generated: **UNCONFIRMED** ("refers readers
to the Brain-1 schematics", which need an Aligni account).

VIO regulator: the Brain-1 SmartVIO code writes a TPS65400 at I2C 0x6a
(`// Disable write protect on TPS65400`, `// TPS65400 VREF = VOUT * 531 - 60`) and range-checks
the result to 120 to 330 (1.20 V to 3.30 V).

Pod I2C address for Port B: the Brain-1 SmartVIO config lists pMCU addresses 0x30 (group 1) and
0x31, 0x32, 0x33 (group 2), and `smartvio -j` prints ports in that order. The user's log (section 1.10) shows
the SZG-DUALSFP on Port B in the second slot, so Port B = **0x31**. The 0x31 row of DNA Table 1 is
R_GA = 84.5 kΩ (nominal 2.944 V). The actual resistor on the Brain-1: **UNCONFIRMED** (schematic
not accessible), but the pod reads the voltage, not the resistor.

Suggested mounting hardware per port (Brain-1 page, summarised by the fetch): 5 mm unthreaded
standoff McMaster-Carr 94669A098, pan-head 10 mm screw 92000A106, hex nut 91828A113 (2 each); or
5 mm M-F standoff 93655A001, 4 mm screw 92000A102, thumb nut 96445A320.

### 2.2 Port B pin list (pins.opalkelly.com, verbatim columns)

Columns: Pin, FPGA pin, Description, PCB length (mm), package length 7012S (mm), I/O bank.

```
PORTB 1   -      SCL
PORTB 2   -      +5V          (+5VDD)
PORTB 3   -      SDA
PORTB 4   -      R_GA
PORTB 5   AA7  Rx  RX0p      28.412  10.291  112
PORTB 6   AA3  Tx  TX0p      28.466  10.231  112
PORTB 7   AB7  Rx  RX0n      28.655  10.048  112
PORTB 8   AB3  Tx  TX0n      28.606  10.065  112
PORTB 9   W8   Rx  RX1p      28.617  10.121  112
PORTB 10  W4   Tx  TX1p      29.674   8.972  112
PORTB 11  Y8   Rx  RX1n      28.782   9.956  112
PORTB 12  Y4   Tx  TX1n      29.775   8.757  112
PORTB 13  U9   GTP Clk REFCLKp  31.437  7.252  112
PORTB 14  P1   S0        34.79   11.814  34
PORTB 15  V9   GTP Clk REFCLKn  31.198  7.491  112
PORTB 16  M3   S1        37.571   8.493  34
PORTB 17  N1   S2        39.409  10.684  34
PORTB 18  N3   S3        37.366   8.667  34
PORTB 19  P2   S4        37.054   9.604  34
PORTB 20  R4   S5        37.003   9.601  34
PORTB 21  P3   S6        37.123  12.198  34
PORTB 22  N5   S7        35.354  10.984  34
PORTB 23  N4   S8        37.812   8.979  34
PORTB 24  N6   S9        31.985  14.412  34
PORTB 25  R5   S10       37.982   8.486  34
PORTB 26  L4   S11       38.679   8.755  34
PORTB 27  M4   S12       40.482   8.773  34
PORTB 28  L5   S13       39.983   7.159  34
PORTB 29  P5   S14       38.189   9.691  34
PORTB 30  R7   S15       33.854  12.335  34
PORTB 31  P6   S16       37.54   12.938  34
PORTB 32  P7   S17       38.993   8.396  34
PORTB 33  U2   P2C_CLKp  42.707  17.316  34
PORTB 34  M2   C2P_CLKp  43.523   9.443  34
PORTB 35  U1   P2C_CLKn  46.423  13.6    34
PORTB 36  M1   C2P_CLKn  43.567   9.238  34
PORTB 37  -    RSVD
PORTB 38  -    RSVD
PORTB 39  -    VIO        (+VIO2)
PORTB 40  -    +3.3V      (+3.3VDD)
```

All 18 single-ended pins (S0 to S17) are connected, in bank 34. Port B's VIO pin is "+VIO2". That
bank 34 VCCO is VIO2 is consistent with this but the schematic was not checked (**UNCONFIRMED**).

### 2.3 GTP lane, quad and refclk mapping

Package pin names from the Vivado 2024.1 BSDL
(`data/parts/xilinx/zynq/public/bsdl/xc7z012s_clg485.bsd`) and placement sites from the routed
checkpoint of the user's earlier Brain-1 build (`brain1_gtp_3g75_lowlat16`, ports LOC'd to these
pins, opened in Vivado 2024.1):

| Port B pins | Signal | FPGA pins | BSDL pin name | Site |
|---|---|---|---|---|
| 6 / 8 | TX0P / TX0N | AA3 / AB3 | MGTPTXP0_112 / MGTPTXN0_112 | GTPE2_CHANNEL_X0Y0 |
| 5 / 7 | RX0P / RX0N | AA7 / AB7 | MGTPRXP0_112 / MGTPRXN0_112 | GTPE2_CHANNEL_X0Y0 |
| 10 / 12 | TX1P / TX1N | W4 / Y4 | MGTPTXP1_112 / MGTPTXN1_112 | GTPE2_CHANNEL_X0Y1 |
| 9 / 11 | RX1P / RX1N | W8 / Y8 | MGTPRXP1_112 / MGTPRXN1_112 | GTPE2_CHANNEL_X0Y1 |
| 13 / 15 | REFCLKP / REFCLKN | U9 / V9 | MGTREFCLK0P_112 / MGTREFCLK0N_112 | IBUFDS_GTE2_X0Y0 |

- The XC7Z012S has one GTP quad (112): sites `GTPE2_CHANNEL_X0Y0..X0Y3`, `GTPE2_COMMON_X0Y0`,
  `IBUFDS_GTE2_X0Y0/X0Y1`.
- Channels 2 and 3 (TX AA5/AB5 and W2/Y2, RX AA9/AB9 and W6/Y6) are not on any SYZYGY port in the
  pin list. Whether they are used elsewhere on the board: **UNCONFIRMED**.
- Opal Kelly's gigabit-transceivers page: "two channels of high speed transceiver lanes connected
  to the Zynq 7000 GTP transceiver pins"; their IBERT setup uses "GTP Location QUAD_112",
  "Refclk Selection MGTREFCLK0 112", "Ref Clk 125.000 MHz".
- MGTREFCLK1_112 (U5/V5) does not appear in the pin list. Whether anything drives it:
  **UNCONFIRMED**. The user's earlier notes say it is not wired; the schematic was not checked.
- Brain-1 oscillator (clock-oscillator page, verbatim): "A fixed-frequency, 50 MHz, low-jitter
  oscillator is included on-board and outputs to the Zynq SoC on pin F16." / "This clock is only
  directly available to the PS portion of the SoC." No GTP reference oscillator is documented. In
  practice the GTP refclk must come from the pod via Port B pins 13/15. This matches the user's
  observation that PLL0 does not lock without a pod.
- AC-coupling capacitors on the Brain-1's refclk or TX/RX traces: **UNCONFIRMED**. The spec
  forbids them on "transceiver lines", and Opal Kelly's own TXR4 breakout puts the refclk caps
  on the pod (section 3).

### 2.4 Single-ended and clock pins on Port B (Vivado 2024.1 `PIN_FUNC`, xc7z012sclg485-1)

| Port B signal | FPGA pin | PIN_FUNC |
|---|---|---|
| S0 | P1 | IO_L16N_T2_34 |
| S1 | M3 | IO_L22N_T3_34 |
| S2 | N1 | IO_L16P_T2_34 |
| S3 | N3 | IO_L21N_T3_DQS_34 |
| S4 | P2 | IO_L18N_T2_34 |
| S5 | R4 | IO_L23N_T3_34 |
| S6 | P3 | IO_L18P_T2_34 |
| S7 | N5 | IO_L19N_T3_VREF_34 |
| S8 | N4 | IO_L21P_T3_DQS_34 |
| S9 | N6 | IO_L19P_T3_34 |
| S10 | R5 | IO_L23P_T3_34 |
| S11 | L4 | IO_L12N_T1_MRCC_34 |
| S12 | M4 | IO_L22P_T3_34 |
| S13 | L5 | IO_L12P_T1_MRCC_34 |
| S14 | P5 | IO_L20N_T3_34 |
| S15 | R7 | IO_L24N_T3_34 |
| S16 | P6 | IO_L20P_T3_34 |
| S17 | P7 | IO_L24P_T3_34 |
| P2C_CLKP / N | U2 / U1 | IO_L14P_T2_SRCC_34 / IO_L14N_T2_SRCC_34 |
| C2P_CLKP / N | M2 / M1 | IO_L15P_T2_DQS_34 / IO_L15N_T2_DQS_34 |

P2C_CLK lands on a clock-capable (SRCC) pair, and S13/S11 form a multi-region clock-capable (MRCC)
pair. The P/N pairing above is the FPGA's. The SYZYGY spec calls S[17:0] "Single-ended I/O", and
whether the Brain-1 routes any S pair as a matched differential pair is **UNCONFIRMED**.

### 2.5 GTP speed limits for this part (DS187 Table 87, speed grade -1C)

"FGTPMAX Maximum GTP transceiver data rate ... 3.75 Gb/s"; "FGTPMIN ... 0.500 Gb/s"; PLL line
rate range for -1: output divider 1 "3.2–3.75", 2 "1.6–3.2", 4 "0.8–1.6", 8 "0.5–0.8" Gb/s;
"FGTPPLLRANGE GTP transceiver PLL frequency range 1.6–3.3 GHz". TXUSRCLK max (-1, 16-bit
path) "234.375 MHz".

---

## 3. Opal Kelly TXR pods: SZG-BRK-TXR, SZG-BRK-TXR4, SZG-DUALSFP, SZG-TST-TXR

Schematics for all three are on Aligni as attachments ("20180105-SZG-BRK-TXR-A02-Schematic.PDF",
"SZG-BRK-TXR-PCB-Altium.zip", "20170626-POD-DUAL-SFP-Schematic.PDF",
"20171017-HUB7012S-Schematic.PDF" for the Brain-1), but Aligni says "Downloading attachments from
public organizations is only available to Aligni account holders." I did not log in, so the
schematic and BOM contents are **UNCONFIRMED**.

### SZG-BRK-TXR (TXR-2 breakout)

- Product page: "Breakout module for SYZYGY Transceiver (TXR2) ports." / "Port I/O pinned out to
  2mm header" / "Transceiver pairs pinned out to paired U.FL connectors" / "SmartVIO configured to
  1.2v to 3.3v for maximum group compatibility" / "Programming header to reprogram AVR / SYZYGY DNA
  controller" / "This peripheral is not compatible with carriers that support the TXR4
  implementation."
- DNA JSON (`syzygy-tools/szg-dna/SZG-BRK/szg-brk-txr.json`): `"max_5v_load": 0`,
  `"max_3v3_load": 10`, `"max_vio_load": 0`, `"is_txr4": false`,
  `"vio": [{ "min": 120, "max": 330 }, ...]`, `"product_version": "A"`.
- Connector: by the spec it must be QTH-020-01-F-D-DP-A; not confirmed from its BOM
  (**UNCONFIRMED**).
- Board dimensions: **UNCONFIRMED** (not on the docs or product page).
- Reference clock: **UNCONFIRMED**. Its docs page has no pin table and does not mention REFCLK,
  oscillators or 125 MHz.
- DNA MCU: "AVR" (product page). Exact part **UNCONFIRMED** (probably the ATtiny44A reference
  design, but not verified).

### SZG-BRK-TXR4 (TXR-4 breakout, for comparison; not usable on the Brain-1)

Docs page, verbatim: "The SZG-BRK-TXR4 includes an onboard 125Mhz LVDS clock oscillator connected
to the REFCLK input SYZYGY pins." / "To use the external MGT REFCLK U.FL inputs, you must remove
C1, C3 and place C4, C5." / "These AC coupling capacitors are 10nF 0603 parts." Breakout table:
REFCLKP pin 13 = U.FL J9, REFCLKN pin 15 = U.FL J12; TX0P/N = J3/J5; TX1P/N = J8/J11;
RX0P/N = J2/J4; RX1P/N = J7/J10.

### SZG-DUALSFP

- Docs pinout (verbatim rows): "13 / 15 | REFCLKp / REFCLKn | REFCLKP / REFCLKN | 125 MHz LVDS
  clock"; TX0 = "SFP1_TDP / SFP1_TDN", TX1 = "SFP2_TDP / SFP2_TDN", RX0 = SFP1_RD, RX1 = SFP2_RD;
  S0..S13 = SFP control lines (same as `Brain-1_Jason/constraints/brain1_gtp.xdc`).
- "Dual SFP+ cage (Amphenol U77-A2114-200T)", "Dual SFP+ receptacles (UE75-A20-6000T)".
- Compatibility: "Nominal 3.3V supply current 360 mA (based on 2x Finisar FTLF8524P2BNV modules)",
  "VIO supply voltage 3.3V", "Total number of I/O 14".
- DNA JSON: `"max_3v3_load": 2000`, `"max_vio_load": 10`, `"vio": [{ "min": 330, "max": 330 }]`.
- Oscillator part, AC coupling, connector P/N, dimensions, MCU part: **UNCONFIRMED**.

### SZG-TST-TXR (test pod)

Docs: REFCLK pins 13/15 "125 MHz reference oscillator"; TX looped to RX through
"0.01 μF AC-coupling capacitor" per line; "The Atmel MCU on the test peripherals contains a
modified version of the normal DNA firmware."

---

## 4. Aaronia BicoLOG 30100

From the Aaronia "BicoLOG Series" datasheet, "Specifications as of 24.04.2023" (re-hosted at
datasheet.sic-components.com), BicoLOG® 30100 block, verbatim:

```
Dimensions [L x W x D]                 350 x 160 x 140 mm                  Nominal Impedance              50 Ohm
Weight                                          350 g                      Calibration Points   104 (5 MHz and 10 MHz steps)
Design                                        Biconical                    RF Connection          SMA (f) or N with adapter
Frequency Range                          30 MHz – 1 GHz                    Tripod Socket                    1/4”
Gain                                      -39 dBi – 1 dBi                  Antenna Factor               20 – 41 dB/m
Max. Transmission Power                 5 W AM (100 MHz)
```

The 2022 Aaronia sheet (Meilhaus-hosted) has identical 30100 numbers. The 2014 series sheet:
"Max. transmission power: 5W AM", "RF connection: SMA (female) or N with", "Weight: 350gr".
Series headline: "Broadband transmission and reception from 20 MHz to 3 GHz".

- Connector: SMA female on the antenna. Aaronia's accessory cables are "SMA plug (male) / SMA plug
  (male)".
- VSWR: **UNCONFIRMED**. Not in any of the three datasheets; aaronia.com returned 403.
- Fed directly at its SMA: it is a passive antenna whose only RF port is that SMA (f), rated for
  transmission at 5 W AM. Whether there is an internal balun or matching network: **UNCONFIRMED**.
- Do not confuse it with the BicoLOG 30100 **X** or **E**. The X is "Active biconical" (BicoLOG X
  datasheet) and should not be transmitted into. The 30100 E is the larger EMC version
  (540 x 225 x 225 mm, 1150 g, -31 to 1 dBi).

---

## 5. Xilinx 7-series GTP (UG482 v1.9, DS187 v1.21)

### 5.1 TX Phase Interpolator PPM Controller: present on GTPE2

UG482 p.111: "The TX Phase Interpolator Parts Per Million (TXPIPPM) Controller module provides
support for dynamically controlling the TX phase interpolator (TX PI). Located in the TX PCS, its
inputs come from the FPGA TX Interface and it outputs to the TX PMA."

Table 3-26 (verbatim, condensed):

```
TXPIPPMEN            In  TXUSRCLK2  1'b0: Disables the TX Phase Interpolator PPM Controller block. The
                                    TX PI is not updated with a PI code and retains the previous PI code.
                                    1'b1: Enables ... The TX PI is updated with a PI code every
                                    TXPI_SYNFREQ_PPM[2:0] cycles.
TXPIPPMOVRDEN        In  TXUSRCLK2  1'b1: Enables direct control of the PI code output to the TX PI in the
                                    TX PMA. Use with TXPPMOVRD_VALUE[6:0] to program the value of PI code.
TXPIPPMSEL           In  TXUSRCLK2  Reserved. This should always be tied to 1'b1.
TXPIPPMPD            In  Async      1'b1: Powers down the TX phase interpolator PPM controller module.
TXPIPPMSTEPSIZE[4:0] In  TXUSRCLK2  TXPIPPMSTEPSIZE[4]: 1'b1: Increments PI code  1'b0: Decrements PI code
                                    TXPIPPMSTEPSIZE[3:0] is the amount to increment or decrement PI code.
                                    Its values range from 0 to 15.
```

Table 3-27: "TXPI_SYNFREQ_PPM[2:0] ... updated every (TXPI_SYNFREQ_PPM[2:0] + 1) cycles. All
values are valid except for 3'b000." / "TXPI_PPM_CFG[7:0] When TXPIPPMOVRDEN = 1'b1, the lower 7
bits of this attribute should be programmed to one of the 128 values output to the TX PI. The most
significant bit needs to be pulsed ... for the TX PI to register the new 7-bit value". Also
`TXPI_GREY_SEL`, `TXPI_INVSTROBE_SEL` ("Reserved. Tied to 1'b0"), `TXPI_PPMCLK_SEL`.

(The port text says "TXPPMOVRD_VALUE[6:0]" but the attribute table calls it `TXPI_PPM_CFG[6:0]`;
it appears to be the same thing.) The Vivado 2024.1 `GTPE2_CHANNEL.v` unisim has inputs
`TXPIPPMEN`, `TXPIPPMOVRDEN`, `TXPIPPMPD`, `TXPIPPMSEL`, `TXPIPPMSTEPSIZE[4:0]` and parameters
`TXPI_PPM_CFG`, `TXPI_SYNFREQ_PPM`, `TXPI_GREY_SEL`, `TXPI_INVSTROBE_SEL`, `TXPI_PPMCLK_SEL`.

**Step size in UI and range: UNCONFIRMED.** UG482 says only that the PI code is 7 bits ("one of
the 128 values"). It does not say how many codes make one UI, the step in UI or ps, or the maximum
ppm offset. Measure it on hardware before relying on it.

### 5.2 TX output swing (UG482 Table 3-28, verbatim)

"TXDIFFCTRL[3:0] ... Driver Swing Control. The default is user specified. All listed values are in
mVPPD."

```
[3:0]     mVPPD        [3:0]     mVPPD
4'b0000   253          4'b1000   743
4'b0001   316          4'b1001   799
4'b0010   377          4'b1010   857
4'b0011   439          4'b1011   909
4'b0100   499          4'b1100   959
4'b0101   561          4'b1101   1002
4'b0110   621          4'b1110   1043
4'b0111   682          4'b1111   1074
```

"TXBUFDIFFCTRL[2:0] ... Pre-driver Swing Control. The default is 3’b100 (nominal value). Do not
modify this value." "TXINHIBIT ... When High, this signal blocks transmission of TXDATA and forces
GTPTXP to 0 and GTPTXN to 1." "TXELECIDLE ... forces GTPTXP and GTPTXN both to Common mode".

DS187 Table 85 (GTP TX DC): "DVPPOUT Differential peak-to-peak output voltage ... Transmitter
output swing is set to maximum setting  Min 1000 mV"; "VCMOUTDC ... VMGTAVTT – DVPPOUT/4";
"ROUT Differential output resistance 100 Ω"; "VCMOUTAC Common mode output voltage: AC coupled
1/2 VMGTAVTT"; "TOSKEW Transmitter output pair (TXP and TXN) intra-pair skew  Max 12 ps";
"CEXT Recommended external AC coupling capacitor 100 nF". DS187 Table 92: "TRTX TX rise time
20%–80%  Typ 50 ps", "TFTX TX fall time 80%–20%  Typ 50 ps", "TLLSKEW TX lane-to-lane skew ...
Max 500 ps" (note 1: "Using same REFCLK input with TX phase alignment enabled"), "TJ3.75 Total
Jitter ... 0.30 UI", "DJ3.75 Deterministic Jitter ... 0.15 UI". Recommended
VMGTAVTT 1.17/1.2/1.23 V, VMGTAVCC 0.97/1.0/1.03 V.

UG482 checklist: "Transmitter should be AC coupled to the receiver. The recommended value for the AC
coupling capacitors is 100 nF." / "If a transmitter is not used leave the associated pin pair
unconnected." / "If a receiver is not used connect the associated pin pair to ground."

### 5.3 Reference clock input (MGTREFCLK)

DS187 Table 86, verbatim:

```
VIDIFF   Differential peak-to-peak input voltage   350   –   2000   mV
RIN      Differential input resistance               –   100   –    Ω
CEXT     Required external AC coupling capacitor     –   100   –    nF
```

DS187 Table 89: "FGCLK Reference clock frequency range 60 – 660 MHz"; "TRCLK Reference clock rise
time 20% – 80%  Typ 200 ps"; "TFCLK ... 200 ps"; "TDCREF Reference clock duty cycle Transceiver PLL
only 40 – 60 %". DS187 Table 1 (absolute max): "VMGTREFCLK Reference clock absolute input voltage
–0.5 to 1.32 V".

UG482 p.225: "The reference clock input is to be externally AC coupled." UG482 p.226: "The
dedicated differential reference clock input pair MGTREFCLKP/MGTREFCLKN is internally terminated
with 100Ω differential impedance. The common mode voltage of this differential reference clock
input pair is 4/5 of MGTAVCC, or nominal 0.8V." GTP Reference Clock Checklist (p.226): "Provide AC
coupling between the oscillator output pins and the dedicated GTP Quad clock input pins." / "Ensure
that the differential voltage swing of the reference clock is the range as specified in DS181,
(the nominal range is 350 mV – 2,000 mV, and the nominal typical value is 1,200 mV)." / "Provide a
dedicated point-to-point connection between the oscillator and GTP Quad clock input pins." Figure
5-8 shows an LVDS oscillator with two "0.1µF" series caps; Figure 5-9 shows LVPECL with "240 Ω"
bias resistors and "0.1µF" caps. Table 5-14: "The recommended value for LVDS is 100 nF." / "If
reference clock input is not used leave the associated pin pair unconnected." / "Reference Clock
Power: The GTP reference clock input circuit is powered by MGTAVCC."

### 5.4 Reference clock jitter

**Not specified.** DS187 v1.21 has no GTP reference-clock jitter or phase-noise table (searched for
"jitter" and "phase noise"; the only refclk items are frequency, rise/fall time and duty cycle).
UG482 v1.9 says only "Meet or exceed the reference clock characteristics as specified in DS181"
and "... in the standard for which the GTP transceiver provides physical layer support", plus
"Keep impedance discontinuities on the differential transmission lines to a minimum (impedance
discontinuities generate jitter)."

---

## 6. Implications for the pod (derived from the facts above, not quoted)

1. The pod must supply the GTP reference clock on pins 13/15 (P2C), AC-coupled on the pod
   (100 nF nominal per DS187/UG482; Opal Kelly uses 10 nF on SZG-BRK-TXR4), 350 to 2000 mVppd,
   60 to 660 MHz. That clock must come from the GPSDO chain; the Brain-1 has none of its own.
2. TX0 and TX1 (pins 6/8, 10/12) arrive DC-coupled from the GTP, CML referenced to MGTAVTT
   (1.2 V). The pod must AC-couple them. Ground RX0/RX1 (pins 5/7, 9/11) on the pod, since the
   pod is TX-only ("Peripherals should connect unused pins to ground").
3. Power on the pod comes only from +5 V (pin 2), +3.3 V (pin 40) and VIO (pin 39), with a 2 A
   limit each. There is no 12 V. VIO on Port B is shared with Ports C and D, and defaults to the
   lowest voltage every pod in the group accepts (1.20 V with no DNA).
4. To claim SYZYGY compliance the pod needs a pMCU with DNA (ATtiny44A + avr-dna-fw), a 10 kΩ 1 %
   R_GA pull-up to +3.3 V, `is_txr4: false`, a programming header, and a Compatibility Table in its
   docs. It also needs output gating: the spec's VIO rule covers "clock, and transceiver" outputs,
   so the REFCLK driver into pins 13/15 must stay off (0 V or high-Z) until the pod sees VIO good.
   The firmware's sequencer (ADC input + enable output) is the reference way to do that.
5. On the Brain-1, a pod without a pMCU still gets +5 V and +3.3 V, and VIO2 still comes up (at
   1.2 V if nothing else is in group 2). A VIO-good detector on the pod must therefore accept
   whatever VIO the DNA asks for, or the REFCLK gate never opens.
6. Single-ended fabric pins are available on Port B: S0 to S17 (bank 34), P2C_CLK (SRCC pair),
   C2P_CLK, and the S13/S11 MRCC pair. These could carry 1PPS, a fabric copy of the reference,
   or control lines, subject to VIO2's voltage.

## 7. UNCONFIRMED items (collected)

- SZG-BRK-TXR: reference-clock arrangement, board dimensions, connector P/N, MCU part (schematic
  needs an Aligni account).
- SZG-DUALSFP: oscillator part, AC coupling, dimensions, connector P/N, MCU part.
- Brain-1: whether MGTREFCLK1 (U5/V5) or GTP channels 2/3 are connected to anything; whether the
  carrier has AC caps on the refclk or TX lines; the actual R_GA resistor on Port B (the 0x31 address itself is confirmed by the user's log);
  whether bank 34 VCCO = VIO2 (consistent with the pin list, schematic unchecked); how the 5 V and
  3.3 V port rails are generated and whether the 3.3 V "2 A" is shared.
- GTP TX PI: step size in UI, number of codes per UI, maximum ppm range.
- GTP refclk jitter / phase-noise requirement (not published for GTP in DS187 v1.21).
- BicoLOG 30100: VSWR; internal balun or matching.
- Spec internal inconsistency: 10 mm overlap in text vs 12.00 mm in Figures 5/6 and the KiCad
  template; SDA "C2P" in Table 6 vs "BIDIR" in Table 3.
