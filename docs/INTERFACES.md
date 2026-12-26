# DroneChirp-ECP5 interfaces: what the ECP5, the pMCU and the pod's chips say to each other

The one place the schematic, the pMCU firmware (`firmware/`) and the gateware (`gateware/`) agree on. Phase 1
(2026-11-25): the pin plan is provisional until the escape is routed (phase 2 may permute buses within their banks;
`gen/fpga.py` is rerun and this file, the LPF and the schematic follow). The pod's own interfaces that did not change
(its registers, the heater loops, the band codes, the flip-flops' bias) are in `docs/INTERFACES_POD.md`, sections 3.2
and 3.4-3.7, and still hold; this file says what is different.

**Sources of truth:** `gen/fpga.py` -> `build/fpga_pins.json` (every ball) -> `gen/lpf.py` -> `gateware/dronechirp_ecp5.lpf`;
`tools/pin_doc.py` writes section 1's table from the same file.

## 1. The FPGA's pins (LFE5UM5G-45F-8BG381I)

Every bank's VCCIO is +3V3, so every single-ended line is LVCMOS33. The footprint also takes the
LFE5UM5G-25F-8BG381C: it has no DCU1 (the MMCX test port and the monitor sampler) and leaves six I/O balls unconnected (A15, C9, D10, E10, M5,
T16), none of which this plan uses. Directions are the FPGA's.

<!-- pinmap:begin -->
| Group | Signal | Ball | Bank | Pad / dual function | Dir | Use |
|---|---|---|---|---|---|---|
| SDRAM | `SDRAM_A0` | D13 | 1 | PT53A | out |  |
| SDRAM | `SDRAM_A1` | A14 | 1 | PT56A | out |  |
| SDRAM | `SDRAM_A2` | C14 | 1 | PT56B | out |  |
| SDRAM | `SDRAM_A3` | D14 | 1 | PT58A | out |  |
| SDRAM | `SDRAM_A4` | E14 | 1 | PT58B | out |  |
| SDRAM | `SDRAM_A5` | E15 | 1 | PT71B | out |  |
| SDRAM | `SDRAM_A6` | B15 | 1 | PT69A | out |  |
| SDRAM | `SDRAM_A7` | C15 | 1 | PT69B | out |  |
| SDRAM | `SDRAM_A8` | D15 | 1 | PT71A | out |  |
| SDRAM | `SDRAM_A9` | A16 | 1 | PT74A | out |  |
| SDRAM | `SDRAM_A10` | C13 | 1 | PT51B | out |  |
| SDRAM | `SDRAM_A11` | B16 | 1 | PT74B | out |  |
| SDRAM | `SDRAM_A12` | C16 | 1 | PT76A | out |  |
| SDRAM | `SDRAM_BA0` | C7 | 0 | PT11B | out |  |
| SDRAM | `SDRAM_BA1` | E6 | 0 | PT6A | out |  |
| SDRAM | `SDRAM_CAS_N` | D6 | 0 | PT6B | out |  |
| SDRAM | `SDRAM_CKE` | A7 | 0 | PT18A | out |  |
| SDRAM | `SDRAM_CLK` | D7 | 0 | PT9B | out |  |
| SDRAM | `SDRAM_CS_N` | B6 | 0 | PT4B/ULC_GPLL1C_IN | out |  |
| SDRAM | `SDRAM_DQ0` | D11 | 1 | PT42A/PCLKT1_1 | inout |  |
| SDRAM | `SDRAM_DQ1` | E11 | 1 | PT42B/PCLKC1_1 | inout |  |
| SDRAM | `SDRAM_DQ2` | D12 | 1 | PT47A/GR_PCLK1_0 | inout |  |
| SDRAM | `SDRAM_DQ3` | A12 | 1 | PT49A | inout |  |
| SDRAM | `SDRAM_DQ4` | B12 | 1 | PT44A/PCLKT1_0 | inout |  |
| SDRAM | `SDRAM_DQ5` | C12 | 1 | PT44B/PCLKC1_0 | inout |  |
| SDRAM | `SDRAM_DQ6` | E13 | 1 | PT53B | inout |  |
| SDRAM | `SDRAM_DQ7` | A13 | 1 | PT49B | inout |  |
| SDRAM | `SDRAM_DQ8` | A17 | 1 | PT80A | inout |  |
| SDRAM | `SDRAM_DQ9` | B17 | 1 | PT78A | inout |  |
| SDRAM | `SDRAM_DQ10` | C17 | 1 | PT78B | inout |  |
| SDRAM | `SDRAM_DQ11` | A18 | 1 | PT83A | inout |  |
| SDRAM | `SDRAM_DQ12` | B18 | 1 | PT80B | inout |  |
| SDRAM | `SDRAM_DQ13` | A19 | 1 | PT85A/URC_GPLL1T_IN | inout |  |
| SDRAM | `SDRAM_DQ14` | B19 | 1 | PT83B | inout |  |
| SDRAM | `SDRAM_DQ15` | B20 | 1 | PT85B/URC_GPLL1C_IN | inout |  |
| SDRAM | `SDRAM_DQMH` | D16 | 1 | PT76B | out |  |
| SDRAM | `SDRAM_DQML` | B13 | 1 | PT51A | out |  |
| SDRAM | `SDRAM_RAS_N` | A6 | 0 | PT4A/ULC_GPLL1T_IN | out |  |
| SDRAM | `SDRAM_WE_N` | C6 | 0 | PT11A | out |  |
| Ethernet (RGMII, MDIO) | `ETH_INT_N` | F17 | 2 | PR17A | in |  |
| Ethernet (RGMII, MDIO) | `ETH_MDC` | F20 | 2 | PR26C | out |  |
| Ethernet (RGMII, MDIO) | `ETH_MDIO` | F19 | 2 | PR26B | inout |  |
| Ethernet (RGMII, MDIO) | `ETH_RST_N` | F18 | 2 | PR14D | out |  |
| Ethernet (RGMII, MDIO) | `ETH_RXC` | J20 | 2 | PR32C/PCLKT2_0 | in |  |
| Ethernet (RGMII, MDIO) | `ETH_RXD0` | C18 | 2 | PR11A/URC_GPLL0T_IN | in |  |
| Ethernet (RGMII, MDIO) | `ETH_RXD1` | D20 | 2 | PR23C/VREF1_2 | in |  |
| Ethernet (RGMII, MDIO) | `ETH_RXD2` | D19 | 2 | PR23B | in |  |
| Ethernet (RGMII, MDIO) | `ETH_RXD3` | D18 | 2 | PR14A | in |  |
| Ethernet (RGMII, MDIO) | `ETH_RX_CTL` | C20 | 2 | PR23A | in |  |
| Ethernet (RGMII, MDIO) | `ETH_TXC` | D17 | 2 | PR11B/URC_GPLL0C_IN | out |  |
| Ethernet (RGMII, MDIO) | `ETH_TXD0` | E19 | 2 | PR23D | out |  |
| Ethernet (RGMII, MDIO) | `ETH_TXD1` | E18 | 2 | PR14C | out |  |
| Ethernet (RGMII, MDIO) | `ETH_TXD2` | E17 | 2 | PR14B | out |  |
| Ethernet (RGMII, MDIO) | `ETH_TXD3` | E16 | 2 | PR11C | out |  |
| Ethernet (RGMII, MDIO) | `ETH_TX_CTL` | E20 | 2 | PR26A | out |  |
| FT2232H serial | `FTDI_DTR_N` | G16 | 2 | PR17C | in | BDBUS4, an input |
| FT2232H serial | `FTDI_RTS_N` | G18 | 2 | PR17B | in | BDBUS2, an input |
| FT2232H serial | `UART_RX` | F16 | 2 | PR11D | in | from the FT2232H's BDBUS0 (TXD) |
| FT2232H serial | `UART_TX` | G20 | 2 | PR26D | out | to the FT2232H's BDBUS1 (RXD) |
| Pod control | `GNSS_EN` | R20 | 3 | PR62B | out | the GNSS LNAs' LP5907 on (10 k down: off) |
| Pod control | `PMCU_BOOT0` | P20 | 3 | PR62A | out | the pMCU's PA14-BOOT0 through 1 k (10 k down at the pMCU): high across a PMCU_NRST pulse starts its ROM bootloader (I2C on PMCU_SCL/SDA) once the option bit nBOOT_SEL is 0; leave it low or undriven otherwise |
| Pod control | `PMCU_NRST` | P19 | 3 | PR59C | out | the pMCU's NRST, open drain |
| Pod control | `PMCU_SCL` | U19 | 3 | PR65C | out | I2C to the pMCU: the FPGA is the master (4.7 k up) |
| Pod control | `PMCU_SDA` | T19 | 3 | PR65A | inout | I2C to the pMCU (4.7 k up) |
| Pod control | `RX_SEL` | T20 | 3 | PR62C | out | RX muxes: low (10 k down) = loopback taps, high = GNSS samplers |
| Pod control | `TX_EN` | U20 | 3 | PR62D | out | high lets the flip-flops run (with the pMCU's FF_EN); 10 k down, so an unconfigured FPGA leaves them reset |
| Clocks and time | `CLK25` | B11 | 0 | PT38A/PCLKT0_0 | in | 25 MHz oscillator: LiteX's system PLL |
| Clocks and time | `P2C_CLK_N` | F1 | 6 | PL35B/PCLKC6_1 | out |  |
| Clocks and time | `P2C_CLK_P` | G2 | 6 | PL35A/PCLKT6_1 | diff_in | LMK1D1204 OUT1, 312.5 MHz LVDS (AC-coupled, terminated 2 x 49.9 ohm at 1.1 V) |
| Clocks and time | `PPS_F9P` | J3 | 6 | PL38C/GR_PCLK6_1 | in | F9P A's TIMEPULSE (J901 pin 5, JST-GH 6), buffered |
| Clocks and time | `PPS_F9P_B` | H4 | 7 | PL29A/GR_PCLK7_1 | in | F9P B's TIMEPULSE (J902 pin 5), buffered as PPS_F9P |
| Clocks and time | `PPS_GPSDO` | L18 | 3 | PR38C/GR_PCLK3_1 | in | the GPSDO's 1PPS (SMA PPS IN, Schmitt-buffered) |
| LEDs, power status, spares | `BUCK5_PG` | M18 | 3 | PR38D | in | the LM76005's power good (56 k over 100 k from its own 5 V): high = the drone's 5 V buck is up and in regulation |
| LEDs, power status, spares | `LED0` | E7 | 0 | PT9A | out |  |
| LEDs, power status, spares | `LED1` | A8 | 0 | PT18B | out |  |
| LEDs, power status, spares | `LED2` | B8 | 0 | PT15B | out |  |
| LEDs, power status, spares | `LED3` | C8 | 0 | PT15A | out |  |
| LEDs, power status, spares | `PWR_ST` | L17 | 3 | PR38B | in | the TPS2121's ST (10 k up): which source feeds +5V (the drone's buck or USB-C) |
| LEDs, power status, spares | `SPARE3_0` | M17 | 3 | PR41B | in |  |
| LEDs, power status, spares | `SPARE3_1` | N20 | 3 | PR59B | in |  |
| LEDs, power status, spares | `SPARE7_0` | F3 | 7 | PL32B/PCLKC7_1 | in |  |
| LEDs, power status, spares | `SPARE7_1` | G3 | 7 | PL32A/PCLKT7_1 | in |  |
| Telemetry (docs/TELEMETRY.md) | `IMU_INT1` | A3 | 7 | PL14C | in | the LSM6DSO's INT1 (push-pull, active high by default): data ready, to time-stamp against PPS |
| Telemetry (docs/TELEMETRY.md) | `IMU_INT2` | A4 | 7 | PL11A/ULC_GPLL0T_IN | in | the LSM6DSO's INT2 |
| Telemetry (docs/TELEMETRY.md) | `REF_MON_N` | M20 | 3 | PR35B/PCLKC3_1 | out |  |
| Telemetry (docs/TELEMETRY.md) | `REF_MON_P` | L20 | 3 | PR35A/PCLKT3_1 | diff_in | the GPSDO reference (125 MHz in flight, the drone's LBE-1421; 10 MHz in the lab) from REF IN's bypass node through R182 (netlist rp17: no squarer; the LTC6957-1's OUT2 before), AC-coupled, biased at 1.1 V through 1 k (REF_MON_N at the bias); count it (item 1) |
| Telemetry (docs/TELEMETRY.md) | `TRIG_OUT` | A2 | 7 | PL23A | out | TRIG OUT (item 8): through a 74LVC2G17 and 2 x 68 ohm to an MMCX; 10 k down |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_CLK` | D2 | 7 | PL26C | out | eMMC CLK, 52 MHz (HS52): 33 ohm at the FPGA |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_CMD` | D3 | 7 | PL17D | inout | eMMC CMD: 22 ohm, 10 k up |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D0` | D5 | 7 | PL17B | inout | eMMC DAT0-7: 22 ohm each, 47 k up; 4-bit at first (DAT0-3), 8-bit routed |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D1` | E1 | 7 | PL26D | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D2` | E3 | 7 | PL20B | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D3` | E4 | 7 | PL17A | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D4` | E5 | 7 | PL20C | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D5` | F4 | 7 | PL20A | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D6` | F5 | 7 | PL20D | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_D7` | G5 | 7 | PL29B | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `EMMC_RST_N` | H3 | 7 | PL29D | out | eMMC hardware reset: 22 ohm, 47 k up (low resets once RST_n_ENABLE is set) |
| Storage and links (docs/TELEMETRY.md 11-13) | `F9PA_READY` | E2 | 7 | PL32D/PCLKC7_0 | in | F9P A's hot-swap buffer (TCA9511A) READY: high = connected (its F9P powered, start-up done) |
| Storage and links (docs/TELEMETRY.md 11-13) | `F9PA_SCL` | J1 | 6 | PL41B | inout | F9P A's I2C clock, open drain |
| Storage and links (docs/TELEMETRY.md 11-13) | `F9PA_SDA` | K5 | 6 | PL44B/VREF1_6 | inout | F9P A's Qwiic I2C (J901) through a TCA9511A hot-swap buffer: open drain, 2.2 k up, 100 kHz |
| Storage and links (docs/TELEMETRY.md 11-13) | `F9PB_READY` | F2 | 7 | PL32C/PCLKT7_0 | in | F9P B's hot-swap buffer (TCA9511A) READY |
| Storage and links (docs/TELEMETRY.md 11-13) | `F9PB_SCL` | H1 | 6 | PL41C | inout | F9P B's I2C clock, open drain |
| Storage and links (docs/TELEMETRY.md 11-13) | `F9PB_SDA` | J5 | 6 | PL38B | inout | F9P B's Qwiic I2C (J902) through a TCA9511A hot-swap buffer |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_CD_N` | C1 | 7 | PL26A | in | the socket's card-detect switch: low with a card in (10 k up) |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_CLK` | A5 | 7 | PL11B/ULC_GPLL0C_IN | out | microSD CLK, 50 MHz (high speed): 33 ohm at the FPGA |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_CMD` | B1 | 7 | PL23B | inout | microSD CMD: 22 ohm, 47 k up to SD_VDD |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_D0` | B2 | 7 | PL23C/VREF1_7 | inout | microSD DAT0-3: 22 ohm each, 47 k up to SD_VDD; match CLK, CMD and DAT within a few mm |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_D1` | B3 | 7 | PL14D | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_D2` | B4 | 7 | PL14B | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_D3` | B5 | 7 | PL11C | inout |  |
| Storage and links (docs/TELEMETRY.md 11-13) | `SD_PWR_EN` | C2 | 7 | PL23D | out | the card's power switch (TPS22918): high = on; 100 k down (off while unconfigured) |
| Storage and links (docs/TELEMETRY.md 11-13) | `TELEM_CTS` | C5 | 7 | PL11D | in | the Cube's TELEM pin 5 (its RTS), buffered; low = clear to send |
| Storage and links (docs/TELEMETRY.md 11-13) | `TELEM_RTS` | D1 | 7 | PL26B | out | to the Cube's TELEM pin 4 (its CTS), buffered |
| Storage and links (docs/TELEMETRY.md 11-13) | `TELEM_RX` | C3 | 7 | PL17C | in | the Cube's TELEM pin 2 (its TX), buffered |
| Storage and links (docs/TELEMETRY.md 11-13) | `TELEM_TX` | C4 | 7 | PL14A | out | to the Cube's TELEM pin 3 (its RX), buffered |
| SerDes | `DCU1_CH1_RX_N` | Y17 | 51 | HDRXN0_D1CH1 | out |  |
| SerDes | `DCU1_CH1_RX_P` | Y16 | 51 | HDRXP0_D1CH1 | out | unused channel: RX grounded (TN-02038 3.8) |
| SerDes | `DCU1_CH1_TX_N` | W18 | 51 | HDTXN0_D1CH1 | out |  |
| SerDes | `DCU1_CH1_TX_P` | W17 | 51 | HDTXP0_D1CH1 | out | unused channel: TX open |
| SerDes | `REFCLK1_N` | W20 | 51 | REFCLKN_D1 | out |  |
| SerDes | `REFCLK1_P` | Y19 | 51 | REFCLKP_D1 | out | DCU1 REFCLK <- LMK1D1204 OUT3 (DCU1 may also share DCU0's) |
| SerDes | `REFCLK_N` | Y12 | 50 | REFCLKN_D0 | out |  |
| SerDes | `REFCLK_P` | Y11 | 50 | REFCLKP_D0 | out | DCU0 REFCLK <- LMK1D1204 OUT0, 312.5 MHz (x16 = 5 Gb/s) |
| SerDes | `RX0_N` | Y6 | 50 | HDRXN0_D0CH0 | out |  |
| SerDes | `RX0_P` | Y5 | 50 | HDRXP0_D0CH0 | out | DCU0 ch0 RX <- RX mux U711 (100 nF; 1 k bias at the mux) |
| SerDes | `RX1_N` | Y8 | 50 | HDRXN0_D0CH1 | out |  |
| SerDes | `RX1_P` | Y7 | 50 | HDRXP0_D0CH1 | out | DCU0 ch1 RX <- RX mux U811 |
| SerDes | `RX2_N` | Y15 | 51 | HDRXN0_D1CH0 | out |  |
| SerDes | `RX2_P` | Y14 | 51 | HDRXP0_D1CH0 | out | DCU1 ch0 RX <- the fifth sampler (U1403) Q, 100 nF (item 10) |
| SerDes | `TX0_N` | W5 | 50 | HDTXN0_D0CH0 | out |  |
| SerDes | `TX0_P` | W4 | 50 | HDTXP0_D0CH0 | out | DCU0 ch0 TX -> flip-flop A (100 nF at the flip-flop) |
| SerDes | `TX1_N` | W9 | 50 | HDTXN0_D0CH1 | out |  |
| SerDes | `TX1_P` | W8 | 50 | HDTXP0_D0CH1 | out | DCU0 ch1 TX -> flip-flop B |
| SerDes | `TX2_N` | W14 | 51 | HDTXN0_D1CH0 | out |  |
| SerDes | `TX2_P` | W13 | 51 | HDTXP0_D1CH0 | out | DCU1 ch0 TX -> MMCX J1003/J1004 (100 nF), a test port |
| Flash and configuration | `CFG0` | U4 | 8 | CFG_0 | out |  |
| Flash and configuration | `CFG1` | T4 | 8 | CFG_1 | out |  |
| Flash and configuration | `CFG2` | R4 | 8 | CFG_2 | out |  |
| Flash and configuration | `DONE` | Y3 | 8 | DONE | out | 4.7 k up; the DONE LED, the FT2232H's ADBUS5 |
| Flash and configuration | `FLASH_CS_N` | R2 | 8 | PB15A/HOLDN/DI/BUSY/CSSPIN/CEN | out |  |
| Flash and configuration | `FLASH_IO0` | W2 | 8 | PB11B/D0/MOSI/IO0 | inout |  |
| Flash and configuration | `FLASH_IO1` | V2 | 8 | PB11A/D1/MISO/IO1 | inout |  |
| Flash and configuration | `FLASH_IO2` | Y2 | 8 | PB9B/D2/IO2 | inout |  |
| Flash and configuration | `FLASH_IO3` | W1 | 8 | PB9A/D3/IO3 | inout |  |
| Flash and configuration | `FLASH_SCK` | U3 | 8 | CCLK/MCLK/SCK | out | CCLK, through 33 ohm (USRMCLK in the gateware) |
| Flash and configuration | `INITN` | V3 | 8 | INITN | out | 4.7 k up; the FT2232H's ADBUS6 |
| Flash and configuration | `JTAG_TCK` | T5 | 40 | TCK | out |  |
| Flash and configuration | `JTAG_TDI` | R5 | 40 | TDI | out |  |
| Flash and configuration | `JTAG_TDO` | V4 | 40 | TDO | out |  |
| Flash and configuration | `JTAG_TMS` | U5 | 40 | TMS | out |  |
| Flash and configuration | `PROGRAMN` | W3 | 8 | PROGRAMN | out | 4.7 k up; the PROG button and the FT2232H's ADBUS7 (1 k) pull it low |
| Flash and configuration | `WDT_KICK` | V1 | 8 | PB6B/D4/MOSI2/IO4 | out | the MAX6369's WDI (10 k down): toggle it at 1 Hz or faster; 10-30 s without an edge and PROGRAMN is pulled low for 100-300 ms.  The timer is off while DONE is low |
<!-- pinmap:end -->

**Banks:** 0 and 1 (north) the SDRAM, the 25 MHz clock and the LEDs; 2 (east, upper) Ethernet and the FT2232H's
serial port; 6 (west, lower, toward the pod's clock section and DCU0) the pod side; 3 and 7 spare (two balls each on
test pads); 8 the flash and configuration. The SDRAM's clock is on bank 0, which has output DDR registers
(ECP5-2ADC-2DAC REVB 1: bank 8 has none).

**What an unconfigured FPGA leaves:** TX_EN, RX_SEL and GNSS_EN low (10 k pull-downs and the ECP5's own weak
pull-downs while it configures): the flip-flops reset, the muxes on loopback, the LNAs off. The delay chip's word
comes from its TCA6416A (U107), whose ports power up as inputs: every D line, LEN, SETMIN and SETMAX read LOW (the
chip's 75 k pull-downs; 2.2 k on the ECL three), so the delay is transparent at D = 0, the minimum. PMCU_NRST released
(open drain).

## 2. Clocks

| Clock | Frequency | From | To |
|---|---|---|---|
| reference in | 10-200 MHz: square, or sine +6 to +16 dBm. In flight **125 MHz**, the LBE-1421's OUT2 (the owner, 2026-12-01; docs/HARNESS.md); 10 MHz stays a lab reference | REF IN SMA | from netlist rp17 the LTC6957-1 (U101) is DNP and R180/R181 (0 ohm) carry REF IN round it to the LMX2572's OSCin; the plan is fPD 31.25 MHz, N 80 (firmware/README.md) |
| bit clock | **5.000 GHz** | LMX2572 RFoutA (VCO direct) | ADCLK944 U103: Q0 flip-flop A, Q2 flip-flop B, **Q1 the second fan-out**, **Q3 the monitor output** (5 GHz detector, CLK TP) |
| sampler clock | 5.000 GHz | U103 Q1 | **ADCLK944 U1401** (telemetry sheet, +2V5_SMP): Q0 GNSS sampler 0, Q1 GNSS sampler 1, Q2 the fifth (monitor) sampler; every sampler on this stage (docs/TELEMETRY.md item 10) |
| transceiver reference | **312.5 MHz** = 5000 / 16 | LMX2572 RFoutB, CHDIV 16, made deterministic by SYNC (`PLL_SYNC`, the pMCU's) | **MC100EP196B** (U105, 2.4 ns + D x 10 ps), AC-coupled in and out, then the LMK1D1204's IN0 |
| DCU0 REFCLK | 312.5 MHz | LMK1D1204 OUT0 (AC-coupled) | REFCLKP/N_D0 (Y11/Y12); DCU x16 = **5 Gb/s** (TN-02206 Table 8.1; 50-320 MHz, DS Table 3.29) |
| fabric clock | 312.5 MHz | LMK1D1204 OUT1 (AC-coupled) | `P2C_CLK` on G2/F1 (PCLKT6_1/PCLKC6_1), LVDS, terminated 2 x 49.9 ohm at 1.1 V |
| DCU1 REFCLK | 312.5 MHz | LMK1D1204 OUT3 (AC-coupled) | REFCLKP/N_D1 (Y19/W20): DCU1 can run from its own reference as well as DCU0's |
| test point | 312.5 MHz | LMK1D1204 OUT2 (100 ohm across it) | MMCX J106 (REFCLK TP) through 470 ohm and 100 nF (a pick-off and a DC block) |
| reference monitor | the reference: 125 MHz in flight, 10 MHz in the lab | REF IN's bypass node through R182 (rp17: no squarer), 100 nF a leg | `REF_MON` on L20/M20 (PCLKT3_1/PCLKC3_1), LVDS, AC-coupled, biased at 1.1 V (1 k on P, 49.9 ohm on N), about 0.5-1.7 V p-p: count it against CLK25 and PPS (item 1) |
| system clock | 25 MHz | oscillator X1001 | `CLK25` on B11 (PCLKT0_0): LiteX's PLL (sys about 62.5 MHz) |
| Ethernet | 125 MHz (RGMII RXC) | RTL8211FI | `ETH_RXC` on J20 (PCLKT2_0); the PHY's own 25 MHz crystal |
| USB | 12 MHz | crystal on the FT2232H | |
| time | 1 PPS | the GPSDO (PPS IN SMA, buffered) and the ZED-F9P (JST-GH, buffered) | `PPS_GPSDO` L18, `PPS_F9P` J3 (GR_PCLK balls); the pMCU's TIM2 also sees PPS_GPSDO |

**Alignment (coordinator's plan, PLAN.md 3.1):** the gateware sweeps the MC100EP196B's 10-bit word (10 ps steps)
against the loopback tap to centre the SerDes' data in the flip-flops' 200 ps eye, then raises LEN to hold it.
**Since 2026-11-25 the word is an I2C write** (the coordinator: 14 lines off the cold slot's bridges): a TCA6416A,
U107, at **0x20 on the FPGA-pMCU bus** (`PMCU_SDA`/`PMCU_SCL`; the pMCU is 0x31), its ports push-pull on +3V3_DLY:

| port | MC100EP196B | note |
|---|---|---|
| P00-P07 | D0-D7 (pins 23, 25, 26, 27, 29, 30, 31, 32) | straight (LVCMOS mode) |
| P10, P11 | D8, D9 (pins 1, 2) | straight |
| P12 | LEN (10) | 1 k, 2.2 k down: high holds the word, low is transparent |
| P13, P14 | SETMIN (11), SETMAX (12) | the same network; either overrides the word (min / max); leave both low |
| P15 | FTUNE (17) | through a DNP 4.7 k: a two-level trim, not fitted (10 k / 10 k hold FTUNE at mid-supply) |
| P16 | PE42540 U1402's V1: **`MON_SEL`** (since 2026-11-27) | 0 = channel A's post-filter tap (RF1), 1 = channel B's (RF2); R1413 (10 k down) holds A while the port is an input |
| P17 | - | spare, unconnected |

Write the output register (0x02, 0x03) before the configuration register (0x06, 0x07; 0 = output), so no port
glitches high on the way. The ports read back (0x00, 0x01). A sweep step is one 3-byte write (about 70 us at
400 kHz); with LEN low the new word takes effect as it lands, so set LEN high to change all ten bits at once.

## 3. The pMCU (STM32G071CBU6): what changed from the pod

| Pin | Port | Pod net | **This board** | Note |
|---|---|---|---|---|
| 45, 46 | PB6, PB7 (I2C1, AF6) | `SZG_SCL`, `SZG_SDA` (the Brain-1's SmartVIO controller) | `PMCU_SCL`, `PMCU_SDA`: **the FPGA is the master** | 4.7 k pull-ups to +3V3 on the board (the carrier had them). PB6/PB7, as the netlist's U407 has them (this row said PB8/PB9, which are pins 47/48, PLL_SYSREFREQ and REFBUF_SEL); also the STM32's I2C bootloader pins |
| 11 | PA0 (ADC IN0) | `R_GA` (the DNA's address) | **`WDT_EN`** (netlist rp15): an output, active high, that arms the configuration watchdog U1004 with DONE (U1005, U1006); 10 k to ground (R1027) | high-impedance (pMCU blank, in reset or in its bootloader) means the watchdog is disabled; until 2026-11-27 it read `MON_CC1` |
| 12 | PA1 | `VIO_MON` | **`HEAT_ARM`** (netlist rp14): an output, active high, that feeds `THERM_N`'s 2.2 k pull-up; 1 k to ground | high-impedance (pMCU blank, in reset or in its bootloader) means every heater off; section 8 |
| 34 | PA12 | `TX_EN_3V3` (S0 through a 74LVC1T45) | `TX_EN`, the FPGA's ball directly (10 k down) | no translator: the FPGA's bank is at 3.3 V |
| 17 | PA6 (ADC IN6) | `S_ALERT_N` (10 k to VIO) | **`ADC_FTUNE`** (2026-11-27): the MC100EP196B's FTUNE node through 10 k (R1435), about 1.65 V | ALERT_N is gone: the FPGA polls STATUS and ALERT_LATCH over the I2C (the coordinator's item 4) |
| 37 | PA15 (TIM2 CH1) | `PPS_3V3` | `PPS_GPSDO` (the same buffer; also an FPGA ball) | |
| 1, 2 | PC13, PC14 | `LED_LOCK`, `LED_HEAT`, each sourcing its LED through 1 k | `LED_LOCK`, `LED_HEAT`: **the pins sink** (netlist rp14): each LED hangs from +3V3 through 1 k, lit when the pin is LOW | PC13-PC15 are fed through the backup-domain switch and must not source an LED's current (DS12232, the pin table's note 1) |
| 10 | NRST | `NRST` | `PMCU_NRST`: also the FPGA's open-drain ball | the FPGA can reset the pMCU; since rp14 2.2 k up and 100 nF at the pMCU |
| 36 | PA14-BOOT0 (SWCLK) | `SWCLK` (the Tag-Connect only) | `SWCLK`, and since netlist rp13 the FPGA's ball P20 (`PMCU_BOOT0`) through 1 k (R444), with 10 k down (R445) | the FPGA can start the ROM bootloader (section 7); an ST-LINK on the Tag-Connect still drives SWCLK |

**Firmware changes these imply (the coordinator's, PLAN.md 5), all made in firmware 1.0 (`firmware/CHANGES-ecp5.md`):**
- **The I2C address** is a fixed 7-bit **0x31** (`HOST_I2C_ADDR`), answering from the pMCU's first main-loop pass, with
  the pod's two-byte sub-address protocol and its register map at 0x4000 + offset (`docs/INTERFACES_POD.md` 3.2, 3.6).
  The DNA is gone: sub-addresses 0x0000-0x0005 and 0x8000-0x8FFF read 0xFF.
- **VIO is gone.** REFBUF_SEL is driven once the PLL is ready (CONTROL[2]); the flip-flops' enable needs CONTROL[0],
  lock, no over-temperature and the end of warm-up; ALERT_N is never gated. STATUS[2] is reserved.
- **USB-only power:** the CC classes, the power source and the heater cap below (3.1).
- **New telemetry** on the sensors' bus (section 4), in the registers below.
- **PMCU_NRST:** nothing in the firmware needs a long reset. A reset (any length the STM32 does not filter, 350 ns or
  more) mutes the outputs and stops REFCLK and P2C_CLK until the PLL is back, about 0.3 s after the release (250 ms of
  rail settling, then programming and lock); the I2C slave answers within a few milliseconds. Drive it open drain
  only: the option bytes keep NRST in its bidirectional reset mode.

### 3.1 The pMCU's registers on this board (firmware 1.0)

The pod's map (`docs/INTERFACES_POD.md` 3.2 and 3.6) holds at 0x4000-0x40FF, with these changes:

| Offset | Name | Change |
|---|---|---|
| 0x04 | `VERSION` | 0x0100: firmware 1.0 (1.x is this board's; the pod's is 0.x) |
| 0x06 | `STATUS` | **[2] `SENS_ALARM`: a slow-ADC reading outside its window** (Vtune outside 0.4-2.8 V, or a detector's level; the block at 0x4200 says which). It was the pod's VIO good. **[13] `USB_LIMIT`: the heaters are limited by the USB-C source** (on USB alone: held off for want of a 3.0 A advertisement, or the limiter's cap below what the loops ask and below HEATER_MAX_MW). [6] now also covers the new rails (RAIL_BAD). [14] also covers the new chips (FAULTS2, SENS_FAULTS) |
| 0x08 | `CONTROL` | [2] 1 = REFCLK runs once the PLL is ready, 0 = held off (no VIO). **[10] new: ALERT_LATCH takes STATUS[13]**; **[11] new: ALERT_LATCH takes STATUS[2]**; since 2026-11-27 (ALERT_N gone) [8]-[11] decide what ALERT_LATCH takes (latch AND mask each pass: an event masked off is not latched, STATUS still shows it live). Default **0x0F06** (the pod's 0x0306 plus [10] and [11]) |
| 0x0E | `SYSREF_DELAY` | kept, but RFoutB is CHDIV 16 here and SYSREF is off: no effect (the FPGA's MC100EP196B aligns the data) |
| 0x16 | `HEATER_MAX_MW` | the host's limit (default and maximum 9000, `HEATER_MAX_MW_DEFAULT` and `HEATER_MAX_MW_LIMIT`); the power source may cap it further (0x104). A lower value now takes effect at once, not at 200 mW/s |
| 0x1A | `ALERT_LATCH` | [2] and [13] latch STATUS[2] and [13]. Since 2026-11-27 the FPGA polls it (and STATUS) at 10 Hz and clears what it reads (write 1 to clear); the gateware's ALERT command (0x35) holds the collected copy |
| 0x80 | `CAL` | adds the slow ADC's two detectors at CAL + 0x1A-0x21: DET_REF's intercept (int16, 0.01 dBm) and slope (uV/dB), then DET_CLK's; defaults the ADL5904's 36.5 mV/dB and -35.2 dBm |
| 0x34-0x3F | `RAIL[0..5]` | [0] the board's whole +5V (U411 ch1, after the mux); [4] the board's whole +3V3 (U411 ch2); [5] reserved, 0 (the pod's VIO) |
| 0x44 | `PPS_COUNT` | rising edges of PPS_GPSDO (PA15) |
| 0x50 | `FAULTS` | [8] reserved, 0 (the pod's "no valid R_GA") |
| 0x60-0x69 | `RAIL_MA[0..4]` | [0] +5V whole without the heaters (20 mohm; they are on +5V_HEAT), [4] +3V3 whole (10 mohm: 4 mA steps) |
| 0x6C | `POWER_IN_MW` | the board's input power: the drone's (INA226, V x I) plus USB's (U1309 ch1, V x I); 8000h only when neither chip answers |

**New: DroneChirp-ECP5's block, 0x4100-0x41FF** (read-only: a write is counted in BAD_WRITES and ignored; 16 bits,
little-endian; telemetry reads 8000h while its chip is missing or failed):

| Offset | Sub-address | Name | Bits and units |
|---|---|---|---|
| 0x100 | 0x4100 | `POWER_SOURCE` | 0 not yet known (no telemetry cycle yet; the heaters held at 0), 1 USB-C only, 2 the drone |
| 0x102 | 0x4102 | `USB_CC` | [1:0] the USB-C source's advertisement, from the higher CC line: 0 none (below 0.20 V), 1 default USB (0.20-0.66 V), 2 1.5 A (0.66-1.23 V), 3 3.0 A (1.23 V and above); [2] 1 = on CC2; [15:3] 0.  A new class must hold 2 readings of U1204 (the ADS7128 at 0x10 by the USB-C, read every 10 ms: about 20 ms) since 2026-11-27 (it was 4 ADC scans of PA0/PA1); a missed reading counts as no source |
| 0x104 | 0x4104 | `HEATER_CAP_MW` | mW: the four heater groups' total limit in effect, min(HEATER_MAX_MW, SOURCE_CAP_MW) |
| 0x106 | 0x4106 | `SOURCE_CAP_MW` | mW: what the power source allows. On the drone: F1301's input-current cap (9000 at most; the drone current held under the fuse's derated rating at U1413's temperature, firmware/src/config.h "F1301"), and with USB-C attached too no more than (2.7 A - +5V's current) x 4.6 V (`USB_ATTACHED_V_MV`), so losing the drone puts at most 2.7 A on USB. On USB-C at 3.0 A: the limiter's cap. 0 on USB-C below 3.0 A, or while the source is not known |
| 0x108 | 0x4108 | `CC_MV[0]` | mV: MON_CC1 (CC1 through 10 k: the source's Rp across the 5.1 k Rd), read by the ADS7128 U1204 (0x10, AIN0) since 2026-11-27 |
| 0x10A | 0x410A | `CC_MV[1]` | mV: MON_CC2 (U1204 AIN1) |
| 0x10C | 0x410C | `RAIL_BAD` | a bit per rail out of range, held 2 telemetry cycles either way: [0] +5V, [1] +3V3_PLL, [2] +3V3_RF, [3] +2V5_CML, [4] +3V3, [5] VIN, [6] VBUS, [7] +1V2, [8] +1V2_VCCA, [9] +2V5, [10] +5V_BUCK, [11] +3V3_DLY, [12] +2V5_SMP, [13] +5V_HEAT, [14] +2V8_GNSS (with current), [15] the pMCU ADC's own 5 ms check (+5V, +2V5_CML, +3V3). Limits below |
| 0x10E | 0x410E | `FAULTS2` | a bit per new telemetry chip missing or failed: [0] INA3221 U1309 (0x42), [1] INA3221 U1310 (0x43), [2] INA226 U1302 (0x44), [3] INA226 U1420 (0x45), [4] INA226 U1312 (0x46) |
| 0x110-0x12F | 0x4110 | `RAILX_MV[0..15]` | signed mV, the bus voltage at IN- (the rail itself): [0] VIN, the drone input after the LM74800 (INA226, 1.25 mV steps); [1] VBUS after its 50 mohm (VBUS_S); [2] +1V2; [3] +1V2_VCCA; [4] +2V5; [5] +5V_BUCK; [6] +3V3_DLY (INA3221s, 8 mV steps); [7] +2V5_SMP (INA226 0x45); [8] +5V_HEAT (INA226 0x46); [9-15] reserved, 0 |
| 0x130-0x14F | 0x4130 | `RAILX_MA[0..15]` | signed mA, the same order: [0] VIN, 10 mohm (0.25 mA steps); [1] VBUS, 50 mohm (0.8 mA; saturates at 3.28 A; heaters included on USB); [2] +1V2, 10 mohm (4 mA); [3] +1V2_VCCA, 50 mohm; [4] +2V5, 50 mohm; [5] +5V_BUCK, 20 mohm (2 mA); [6] +3V3_DLY, 50 mohm; [7] +2V5_SMP, 50 mohm (0.05 mA); [8] +5V_HEAT, 20 mohm (0.125 mA): the heaters' own current |
| 0x150 | 0x4150 | `HEAT_PWR_MW` | mW: the heaters' measured power, +5V_HEAT's V x I (the commands are HEATER_MW at 0x28) |
| 0x152-0x1FF | | | reserved, reads 0 |

**New: the sensors' block, 0x4200-0x425F** (`firmware/src/sensors.h`; the same layout on the pod, DroneChirp-TXR):
read-only, 16 bits little-endian unless shown, 8000h (8000 0000h for the pressure) while a chip is missing or failed.
Its chips and channels are 4 and 4.1 above; `firmware/src/sensors_config.h` holds this board's map.

| Offset | Sub-address | Name | Bits and units |
|---|---|---|---|
| 0x00 | 0x4200 | `SENS_ALARM` | [0] Vtune outside 0.4-2.8 V, [1] DET_REF, [2] DET_CLK outside -30..+15 dBm at the detector (the ADL5904's specified range, until the board's levels are measured); held two slow cycles either way. Their OR is STATUS[2] |
| 0x02 | 0x4202 | `SENS_FAULTS` | missing or failed: [0] the ADS7128, [1] the BME688, [2] the LSM6DSO, [3] U1204, the CC lines' ADS7128 (2026-11-27; CC_MV reads 8000h while it is unread), [8 + k] TMP1075 k of TEMPX2. Any of them is STATUS[14] |
| 0x04 | 0x4204 | `SENS_INFO` | [1:0] the ADC found: 1 TLA2528, 2 ADS7128 (register 20h tells them apart); [2] the BME68x is a BME688; [11:8] 7, the extra TMP1075s |
| 0x06 | 0x4206 | `IMU_SAMPLES` | acceleration samples in the last vibration window (about 50) |
| 0x08 | 0x4208 | `SENS_CYCLES` | slow cycles (1 s each), wrapping |
| 0x10-0x1F | 0x4210 | `ADC_MV[0..7]` | signed mV, AIN0-AIN7 (12 bits of +3V3: 0.81 mV). Since 2026-11-27 ADC_MV[3] is FTUNE read on the pMCU's PA6 (U1407's AIN3 is no longer read), and ADC_MV[4] is unused |
| 0x20 | 0x4220 | `VTUNE_MV` | signed mV: AIN0, the LMX2572's Vtune |
| 0x22 | 0x4222 | `DET_REF_CDBM` | signed 0.01 dBm at DET_REF's detector: VRMS / slope + intercept (CAL + 0x1A) |
| 0x24 | 0x4224 | `DET_CLK_CDBM` | signed 0.01 dBm at DET_CLK's (CAL + 0x1E) |
| 0x28-0x37 | 0x4228 | `TEMPX2[0..7]` | signed 0.01 C: [0] U1408 the FPGA, [1] U1409 the PHY, [2] U1410 the 5 V buck, [3] U1411 the 3.3 V buck, [4] U1412 the 1.2 V buck, [5] U1413 the 5 V entry, [6] U1414 the clock section; [7] 8000h |
| 0x38 | 0x4238 | `ENV_T_C100` | signed 0.01 C (the BME688) |
| 0x3A | 0x423A | `ENV_RH_C100` | 0.01 %RH |
| 0x3C | 0x423C | `ENV_P_PA` | 32 bits: Pa |
| 0x40-0x45 | 0x4240 | `ACC_MG[0..2]` | signed mg, X Y Z (the LSM6DSO at +-8 g) |
| 0x46-0x4B | 0x4246 | `GYRO_DDPS[0..2]` | signed 0.1 dps, X Y Z (+-1000 dps) |
| 0x4C | 0x424C | `IMU_T_C100` | signed 0.01 C, the IMU's own |
| 0x4E | 0x424E | `VIB_RMS_MG` | mg: the acceleration's RMS about its mean over the last second, the three axes together (50 samples of the 416 Hz output) |
| 0x50-0x55 | 0x4250 | `VIB_AXIS_MG[0..2]` | mg: each axis's |

The ADC, the TMP1075s and the BME688 are read once a second (the BME688 in forced mode: T x2, P x4, H x1, its gas
heater off), the IMU's acceleration at 50 Hz and the rest of it once a second.

**The limits** behind STATUS[6] and RAIL_BAD (2 cycles either way; the reasoning is in `firmware/src/config.h` and
`firmware/CHANGES-ecp5.md` 4): +5V and +5V_HEAT 4.10-5.50 V (+5V on U411 and the ADC); +3V3, +3V3_PLL, +3V3_RF and
+3V3_DLY 3.135-3.465 V; +2V5_CML, +2V5 and +2V5_SMP 2.375-2.625 V; +1V2 1.14-1.26 V; +1V2_VCCA 1.164-1.236 V; +5V_BUCK 4.75-5.25 V and VIN 6.0-26.0 V on
the drone's power only; VBUS 4.36-5.50 V while a USB-C source is attached; +2V8_GNSS 2.7-2.9 V while it carries more
than 5 mA (STATUS[15]).

**The power source and the heaters on USB** (`firmware/src/app.c`):
- **Drone** while the INA226 reads the drone input above 6.0 V: two readings in a row to enter, one to leave. With the
  INA226 missing, +5V_BUCK above 4.5 V (U1310 ch2) stands for it; with neither, USB.
- **The heater cap:** 7.2 W on the drone; on USB-C alone, 0 unless the source advertises 3.0 A.
- **At 3.0 A, a limiter holds VBUS's current (U1309 ch1) at or below 2.7 A.** Every 250 ms it computes
  target = heater power + (2.65 A - I_VBUS) x V_VBUS, within 0-7.2 W:
  - above 2.7 A the cap falls to the target at once, and the heaters with it;
  - below 2.6 A it rises towards the target with a 1 s time constant;
  - between the two it holds, so it does not hunt.
  - Entering USB power starts it at 0. A class that drops cuts the heaters within about 20 ms.
- **Measured in simulation:** about 2.675 A held at 5.4 W of heat with 1.6 A of board load; a +300 mA load step back
  under 2.7 A in 320 ms; the drone unplugged at 7.2 W under 2.7 A in 164 ms.

**For the gateware:**
- `PWR_ST` (the TPS2121's status, an FPGA ball) and `POWER_SOURCE` should agree within a telemetry cycle.
- A bench warm-up on USB holds STATUS[13], and so the alert latch, for minutes: clear CONTROL[10] if the alert should
  mean faults only. (ALERT_N, the pin, is gone since 2026-11-27: the FPGA polls STATUS and ALERT_LATCH.)
- `FAULTS2` and `RAIL_BAD` say which chip or rail; `STATUS[14]` and `[6]` are their summaries.

## 4. Telemetry on the sensors' I2C bus (`SNS_SCL`, `SNS_SDA`: the pMCU's PB13/PB14, I2C2)

| Chip | Address | Channel | Rail | Shunt |
|---|---|---|---|---|
| INA3221 U410 | 0x40 | 1, 2, 3 | +3V3_PLL, +3V3_RF, +2V5_CML (the pod's) | 50 mohm each |
| INA3221 U411 | 0x41 | 1 | **+5V, the board's 5 V without the heaters** (after the main ideal-diode mux U1304) | 20 mohm |
| | | 2 | **+3V3, the board's whole 3.3 V** (the 3.3 V buck's output; its feedback is taken after the shunt) | 10 mohm |
| | | 3 | +2V8_GNSS (the pod's) | 50 mohm |
| INA3221 (power sheet) | **0x42** (A0 to SDA) | 1 | VBUS, the USB-C's 5 V: all of USB's current, the heaters' mux included | 50 mohm |
| | | 2 | +1V2, the FPGA's core | 10 mohm |
| | | 3 | +1V2_VCCA, the SerDes' analog supply (the LDO senses after the shunt) | 50 mohm |
| INA3221 (power sheet) | **0x43** (A0 to SCL) | 1 | +2V5 (VCCAUX and VCCAUXA) | 50 mohm |
| | | 2 | +5V_BUCK, the main drone buck's 5 V before the main mux (the heaters have their own buck) | 20 mohm |
| | | 3 | +3V3_DLY, the delay chip's regulator | 50 mohm |
| **INA226** (power sheet) | **0x44** (A1 to VS, A0 to GND) | | **the drone input**, 0-36 V (the INA3221 stops at 26 V) | 10 mohm |
| TMP117 U505-U508 | 0x48-0x4B | | the heater loops' sensors (the pod's) | |
| TMP1075 U510-U512 | 0x4C-0x4E | | temperature telemetry (the pod's) | |
| **TMP1075 U513** | **0x5F** (A1 to SCL) | | temperature telemetry (the pod's fourth): the far end, by the jacks. Moved in netlist rp14 to make room for U413 | |
| **INA226 U1312** (power sheet) | **0x46** (A1 to VS, A0 to SDA) | | **+5V_HEAT, the heaters alone** (their own TPS2121 U1311: their own LM76005 U1313's +5V_HEAT_BUCK first, VBUS_S on USB) | 20 mohm |
| **INA226 U1420** (telemetry sheet) | **0x45** (A1, A0 to VS) | | **+2V5_SMP**, the samplers' and the second fan-out's rail (new) | 50 mohm |
| **ADS7128 U1407** (telemetry sheet) | **0x17** (ADDR to DECAP) | AIN0-7 | the slow ADC (item 3): the channel map below | |
| **ADS7128 U1204** (USB sheet, beside the USB-C) | **0x10** (ADDR open: R1 and R2 both DNP in its Table 2) | AIN0, AIN1 | `MON_CC1`, `MON_CC2`: the USB-C's CC1/CC2 through 10 k (R1205/R1206 by J1201), AVDD = +3V3 the reference; AIN2-7 unused (2026-11-27: the CC lines no longer cross the board to the pMCU) | |
| **TMP1075 U1408** | **0x58** | | the FPGA (beside U1001) | |
| **TMP1075 U1409** | **0x59** | | the PHY (beside U1101) | |
| **TMP1075 U1410** | **0x5A** | | the 5 V buck (LM76005 U1303) | |
| **TMP1075 U1411** | **0x5B** | | the 3.3 V buck (LM61460 U1305) | |
| **TMP1075 U1412** | **0x5C** | | the 1.2 V buck (TLV62569 U1306) | |
| **TMP1075 U1413** | **0x5D** | | the 5 V entry (the XT30, the LM74800's FETs) | |
| **TMP1075 U1414** | **0x5E** | | the clock section (LMX2572, ADCLK944s, LMK1D1204) | |
| **ADS112C04 U412** (control sheet; in the heated zone beside U201) | **0x47** (A1 to VS, its DVDD; A0 to SCL) | AIN0-3 | lane A's 16-bit level converter (netlists rp13, rp14): the channel map in 4.2 | |
| **ADS112C04 U413** (control sheet; beside U301) | **0x4F** (A1, A0 to SCL) | AIN0-3 | lane B's, wired as U412 | |
| **BME688 U1415** | **0x76** (SDO to GND) | | pressure, humidity, temperature at a cool edge (item 6); its gas heater stays off | |
| **LSM6DSO U1416** | **0x6A** (SA0 to GND) | | 6-axis IMU (item 7); INT1, INT2 to the FPGA (`IMU_INT1`, `IMU_INT2`) | |

U410 channel 3 (+2V5_CML) now carries the transmit side only (the first ADCLK944, both flip-flops). The INA3221s',
INA226s', TMP1075s' and ADS7128's alert outputs are not connected: the pMCU polls them, as on the pod. Free 7-bit
addresses on the bus: 0x50-0x57 and others; 0x47, 0x4F and 0x5F were taken on 2026-12-01 (U412, U413, U513); 0x10 is U1204 (2026-11-27); avoid 0x11-0x16 (the ADS7128 family's).

### 4.1 The ADS7128's channels (0x17; AVDD = +3V3 is its reference: 0.81 mV a step)

| Channel | Signal | Source | Range and scale |
|---|---|---|---|
| AIN0 | `ADC_VTUNE` | the LMX2572's Vtune through 100 k, a TLV9001 follower, 1 k / 1 nF (item 2) | 0-3.3 V, 1:1; healthy 0.4-2.8 V (alert outside) |
| AIN1 | `DET_REF` | ADL5904 U1404: the reference after the 6 dB pad, a 220 ohm tap (item 4) | 36.5 mV/dB, intercept about -35 dBm at the detector; the tap is about -15 dB from REF IN's node after the pad (REF_SQIN, the DNP squarer's input since rp17) |
| AIN2 | `DET_CLK` | ADL5904 U1405: the first fan-out's spare output Q3, 100 pF and a 220 ohm tap (item 4) | as AIN1; the 5 GHz amplitude the flip-flops see |
| AIN3 | - | unused since 2026-11-27 (the FTUNE node's 10 k goes to the pMCU's PA6, `ADC_FTUNE`, section 3) | |
| AIN4 | - | unused since 2026-11-27 (the Cube's TELEM 5 V sense, a DNP divider, was deleted) | |
| AIN5-7 | `ADC_SP5`-`ADC_SP7` | test pads TP14xx | spares |

### 4.2 The ADS112C04s' channels (U412 at 0x47 for lane A, U413 at 0x4F for lane B; netlists rp13 and rp14)

One 16-bit delta-sigma converter beside each transmit flip-flop, in the heated zone, on +3V3_RF. Each has a 2.048 V
reference of its own and a reference input. The two are wired alike. The pMCU's own 12-bit readings of DET_A, DET_B
(PA2, PA3) and +2V5_CML (PA7) stay as they are.

| Input | U412 (lane A) | U413 (lane B) | Source | How to read it |
|---|---|---|---|---|
| AIN0 | `FF_NTC_A_P` | `FF_NTC_B_P` | the upper end of the 10 k NTC on the bottom under the flip-flop (TH201, TH301), fed from +3V3_RF through 100 k | MUX 0000 (AIN0 - AIN1), PGA on, external reference |
| AIN1 | `FF_NTC_A_N` | `FF_NTC_B_N` | the NTC's lower end, which is also REFP; 200 k thin film from there to ground, REFN on ground | (with AIN0) |
| AIN2 | `CML_SNS_A` | `CML_SNS_B` | +2V5_CML at the flip-flop's VCC pin: 16.9 k thin film at the pin, 16.9 k and 100 nF at the converter (1.27 V) | MUX 1010, PGA bypassed, gain 1, internal reference |
| AIN3 | `DET_A` | `DET_B` | the lane's ADL5904 RMS output through 1 k, 100 nF at the pin (36.5 mV/dB; about 0.63 V at the nominal level) | MUX 1011, PGA bypassed, gain 1 or 2, internal reference |

- **The thermometer** is ratiometric: R_ntc = 200 k x code / (gain x 32768), whatever the supply or the current.
  The chain carries 10.9 uA, always on and DC; the NTC dissipates 0.30 uW at 65 C (0.3 mK at its 1 mW/C).
  Gain 64 fits from 59 C up: one code is 0.095 ohm, **1.24 mK** at 65 C (2.56 k, -3.0 %/K). Gain 32 fits from
  37 C, 16 from 18 C, 8 from 1 C. The NTC is a Murata NCP15XH103F03RC: 10 k +-1 %, B(25/50) 3380 K +-1 %,
  B(25/85) 3434 K.
- **The detector:** at gain 1 a code is 62.5 uV, **0.0017 dB** (0.022 dB on the pMCU's ADC); 0.0009 dB at gain 2
  (readings below 1.02 V). The reference is 5 ppm/C typical and 30 at most, and 110 ppm in the first 1000 hours:
  over the zone's +-2 C a 0.63 V reading moves 0.0002 dB typically and 0.001 dB at most. The ADL5904 itself is
  +-0.2 dB over 125 C, about 0.006 dB over the same +-2 C, so the detector now sets the limit.
- **The rail tap:** a code is 125 uV at the rail, 49 ppm, which is 0.00015 dB of output level.
- **Extras the mux gives:** (AVDD - AVSS) / 4 (1101), which is +3V3_RF; the chip's own thermometer.
- DRDY is open and RESET is tied to DVDD. The pMCU polls the conversion-ready bit. Both converters answer the I2C
  general-call reset, so the driver writes all four configuration registers before each conversion.

## 5. The FPGA's other neighbours

- **SDRAM** W9825G6KH-6I (32 MB, 16 bits) on banks 0/1 at 3.3 V. Clock it half a cycle off the command lines
  (ECP5-2ADC-2DAC REVB 19).
- **Flash** W25Q128JVSIQ on the sysCONFIG balls; master SPI boot (CFG[2:0] = 010); x4 after configuration
  (MASTER_SPI_PORT=DISABLE in the LPF), CCLK through USRMCLK.
- **Ethernet** RTL8211FI-CG, RGMII at 3.3 V, PHY address 1, both RGMII delays in the PHY (straps 4.7 k up), MDIO 4.7 k up.
- **USB** FT2232HL: channel A MPSSE JTAG (openFPGALoader -c ft2232), channel B the serial console (UART_RX from its TXD,
  UART_TX to its RXD); ADBUS7 drives PROGRAMN through 1 k (reload), ADBUS5 reads DONE, ADBUS6 INITN. A Tag-Connect
  TC2030 (J1202, copper only) offers JTAG to an external programmer: 1 +3V3, 2 TMS, 3 TDO, 4 TCK, 5 GND, 6 TDI; hold
  the FT2232H's RESET# test pad low first.
- **LEDs** LED0-3 (high = on), DONE (lit when configured).

## 6. What the gateware must set (the board relies on it)

- **REFCLK inputs (DCU0, and DCU1 if used):** AC-coupled on the board, so turn on the input's 100 ohm termination and
  its internal DC bias (TN-02077 6, Figure 6.3: "DC bias on the pins can be supplied by internally generated Vcm on
  ECP5UM and ECP5UM5G"). The ECP5-5G has no internal AC coupling on REFCLK.
- **The receivers** are AC-coupled on the board (100 nF): use the channel's internal termination (50 ohm) to its
  VCCHRX (1.2 V).
- **The delay word is an I2C write to U107 (0x20, the PMCU bus)**, no longer FPGA balls: the 14 bank-6 balls it had
  (DLY_D0-9, LEN, SETMIN, SETMAX, FTUNE) are free; no other ball moved. Write it after the pMCU reports the PLL
  locked (the chip's own regulator may come up after the FPGA configures).
- **PMCU_NRST open drain** (OPENDRAIN=ON in the LPF); **TX_EN low** until the pattern player runs.
- **SDRAM:** its clock half a cycle off the command lines; **RGMII:** both delays are in the PHY (straps).
- **PWR_ST** (the TPS2121's status) reads which source feeds +5V; with USB alone, ask the pMCU to cap the heaters.
- **REF_MON** (L20/M20): LVDS input (no on-chip 100 ohm); from netlist rp17 it carries REF IN's own signal (no squarer), AC-coupled and biased at 1.1 V on the board: 125 MHz in flight (the gateware's constraint and nominal since 2026-12-01; `gateware/firmware/clocks.c` takes a lab 10 MHz too). Count it against CLK25
  and against each PPS edge.
- **WDT_KICK** (V1, bank 8's D4/IO4: a user I/O once configured): toggle it at 1 Hz or faster, from logic for the
  first seconds and then only while the CPU reports itself alive (section 7). Done (2026-12-01, `gateware/cores/wdt.py`):
  4 Hz from the sys clock (CLK25's PLL), a 60 s boot grace, then only on 2.15 s leases the firmware renews every
  100 ms. **PMCU_BOOT0** (P20): low or undriven, except to start the pMCU's bootloader (PodIO CONTROL[5],
  `gateware/firmware/recover.c`).
- **RX2** (DCU1 ch0 RX): the fifth sampler's 1-bit stream at 5 Gb/s, AC-coupled (100 nF): the channel's internal
  50 ohm termination. Its clock is the same 5 GHz as the transmit lanes, through the second fan-out: the gateware
  correlates it with the pattern (docs/TELEMETRY.md item 10).
- **MON_SEL** (since 2026-11-27 U107's P16 on the pMCU bus, no longer ball P20): low (10 k down) = the monitor sampler
  takes channel A's post-filter tap, high = channel B (the absorptive PE42540's V1: V1 0 is RF1). Each channel's 470 ohm
  tap always sees 50 ohm, so selecting never changes the outputs. Keep P16 an output in U107's configuration whenever
  it is driven, and carry the bit in every write of output port 1 (the delay word's D8-D9, LEN, SETMIN, SETMAX share it).
- **ALERT_N** is gone (2026-11-27): poll the pMCU's STATUS (0x4006) and ALERT_LATCH (0x401A). Balls U18 and P20 are free.
- **TRIG_OUT** (A2): drive it (10 k down while unconfigured); the board buffers it to the TRIG OUT MMCX.
- **IMU_INT1/2** (A3/A4): the LSM6DSO's interrupts (push-pull, active high by default); inputs.
- **BUCK5_PG** (M18): the LM76005's power good: high = the drone's 5 V buck is up; low on USB power.
- **The microSD** (bank 7: SD_CLK A5, SD_CMD B1, SD_D0-3 B2-B5, SD_CD_N C1, SD_PWR_EN C2): native 4-bit SD, high-speed
  mode (50 MHz, 3.3 V; LiteSDCard), in a hinged-lid Hirose DM3CS-SF. The board terminates each line at the FPGA (33 ohm
  CLK, 22 ohm the rest) and pulls CMD and DAT0-3 up to the card's switched supply: drive SD_PWR_EN high to power the
  card (100 k down), keep the SD lines low or high-impedance while it is off. SD_CD_N is low with a card in. Fast slew,
  8 mA in the LPF.
- **The eMMC, not fitted: its place, resistors and capacitors only** (bank 7: EMMC_CLK D2, EMMC_CMD D3, EMMC_D0-7 D5 E1 E3 E4 E5 F4 F5 G5, EMMC_RST_N H3): 128 GB, HS52 at
  3.3 V (VCC = VCCQ = +3V3, always on). 33 ohm on CLK, 22 ohm on the rest at the FPGA; CMD 10 k and DAT0-7 47 k up;
  RST_N 47 k up. All 8 data bits are routed. Fast slew, 8 mA. With the chip missing the pull-ups hold every
  line high and the FPGA holds CLK low.
- **The two ZED-F9Ps' Qwiic I2C ports** (bank 6: F9PA_SDA K5, F9PA_SCL J1, F9PB_SDA J5, F9PB_SCL H1; bank 7:
  F9PA_READY E2, F9PB_READY F2): two separate buses (each F9P at 0x42), each through a TCA9511A hot-swap buffer (drawn as the TCA4307 until 2026-12-25; the same pins and levels, no stuck-bus recovery)
  (connected only while that F9P is powered; READY high when connected), 2.2 k up on the FPGA's side, open drain in
  the LPF, 100 kHz. Both TIMEPULSEs: PPS_F9P (J3, F9P A) and **PPS_F9P_B (H4, GR_PCLK7_1)**. J901 (F9P A) and J902 (F9P B),
  JST-GH 6: 1 the Qwiic cable's 3.3 V (sensed only), 2 SDA, 3 SCL, 4 GND, 5 TIMEPULSE, 6 GND.
- **The Cube Orange's TELEM** (TELEM_RX C3, TELEM_TX C4, TELEM_CTS C5, TELEM_RTS D1): a 3.3 V UART through 74LVC2G17
  buffers; idle high (RX), CTS low (clear) with no cable. J1502 (JST-GH 6, Pixhawk standard, a 1:1 cable to the Cube's
  TELEM2): 1 the Cube's 5 V (not used), 2 its TX = our RX, 3 its RX = our TX, 4 its CTS = our RTS, 5 its RTS = our CTS,
  6 GND.

## 7. Recovery with nobody nearby (netlist rp13, 2026-12-01; the watchdog's enable rp15)

Three faults that used to need a person with a USB cable, and what the board now gives for each. The details, the
release steps and the bring-up steps: `docs/RECOVERY.md`.

**The flash map** (W25Q128JV, 16 MB; `gateware/soc.py` `FLASH`, one map for the SoC, the firmware and the PC model):

| Offset | What | Written by |
|---|---|---|
| 0x000000 | the working bitstream (2 MB) | JTAG only |
| 0x200000 | the working firmware (`.fbi`), 768 kB | JTAG (the firmware may) |
| 0x2C0000 | a pMCU image for the bootloader client: 256-byte header, up to 126 kB | the firmware |
| 0x2F0000 | the config record | the firmware |
| 0x300000 | 176 pattern slots of 64 kB, to 0xDFFFFF | the firmware |
| **0xE00000** | **the golden region: golden bitstream (1.5 MB), its firmware at 0xF80000, a pMCU image at 0xFC0000, the jump block at 0xFFFF00 (its 64 kB block reserved)** | **JTAG only** |

**A bad bitstream: the golden image.** No new part. The flash holds two images, and the ECP5 falls back by itself
(TN-02039 6.1.3: on a CRC error or a time-out it loads the golden image through the jump at 0xFFFF00).
- The gateware's release packs the working image at 0x000000, the golden image at 0xE00000, and the jump block in the
  last 256 bytes (Trellis's `ecpmulti`). Not built yet (`docs/RECOVERY.md` 4 lists what it needs).
- **Block protection** keeps the golden region: SR1 = 0x10 (SRP 0, SEC 0, TB 0, BP2:0 = 100) with SR2's CMP 0 protects
  E00000h-FFFFFFh (W25Q128JV 7.1.8). The firmware sets it at every boot, writing the register (non-volatile) only if it
  differs; it never sets SRL, so JTAG can still unprotect it (`openFPGALoader --unprotect-flash`) to write a new golden
  image, and never writes QE. Independently, the firmware refuses any erase or write outside [0x200000, 0xE00000).
- The LiteX BIOS no longer writes the status registers at boot (its generic quad-enable sent 01h 43h 07h, which the JV
  takes as SR1 = 43h, unprotected, and SR2 = 07h, SRL set: `docs/RECOVERY.md` 1). The board's "IQ" part has QE = 1
  from the factory.

**A hung design: the watchdog on PROGRAMN.** U1004, a MAX6369, beside the PROG button.
- The gateware toggles `WDT_KICK`. With no edge for 10-30 s, U1004 pulls PROGRAMN low for 100-300 ms.
- **The kicker** (`gateware/cores/wdt.py`, in every bitstream, test builds included): WDT_KICK toggles at 4 Hz only
  while it holds a lease. A 60 s boot grace from the FPGA's reset covers the BIOS and the firmware's start-up (DHCP
  about 10 s); after that only the firmware's main loop keeps it going, writing a key to the `wdt_kick` CSR every 100 ms
  for a 2.15 s lease. A hung CPU stops the pin within 2.15 s (60 s if it never reached its main loop). A STOP key ends
  the kicks until the next reset (the bring-up test). Builds without a CPU (`tools/dcu_smoke.py`) toggle for ever.
- The ECP5 then loads from the address its running image named (`ecppack --bootaddr`, TN-02039 6.1.3). So the working
  image names the golden image's address, and the golden image names 0x000000. A hung working image lands in the
  golden image; the golden image returns to the working one by stopping its kicks.
- **rp15: the pMCU arms it.** SET2 = DONE AND WDT_EN (U1005), SET0 = NOT SET2 (U1006), SET1 = +3V3: with both high,
  110 (a 10-30 s start-up delay in which edges are ignored, then the 10-30 s time-out); otherwise 011, disabled.
  WDT_EN is the pMCU's PA0 (10 k down): driven from its CONTROL[13], set at power-up from the stored flag CAL_WDT_ARM
  (CAL + 0x28, 0001h); BOOT_OPT [13] reports it as driven. So the watchdog never fires while the FPGA is configuring,
  blank or being programmed over JTAG, nor while the pMCU is blank, in reset or in its ROM bootloader, and the pMCU can
  disarm a bitstream that kicks badly from afar. The host: `dctx_ecp5.py wdt [arm|disarm] [--save]` (CONTROL[13]
  now; `--save` stores CAL_WDT_ARM with CAL_SAVE, CONTROL[15]).
- A bitstream without the kicker reloads every 20-60 s once armed. Lift R1028 (0 ohm) to take the watchdog off
  PROGRAMN.

**A pMCU that will not answer: the boot strap.** R444 and R445 on PA14-BOOT0.
- The pMCU's firmware clears the option bit nBOOT_SEL once (its factory value is 1, which ignores the pin).
- Then: the FPGA drives `PMCU_BOOT0` high, pulls `PMCU_NRST` low for 1 ms or more, releases it, holds BOOT0 high
  10 ms more, and lets go. The ROM bootloader answers on PB6/PB7, the FPGA's own I2C, at 0x51 (AN2606, AN4221).
- A pMCU whose firmware still answers is sent there by its own BOOT_KEY (0xB007), without a reset.
- A blank pMCU needs none of this: the empty-check starts the bootloader by itself. It keeps that flag through resets
  until a power-on (RM0444 2.5.4), so after flashing it the firmware starts the image with Go 0x08000000.
- An ST-LINK that has touched the chip since power-up makes it ignore BOOT0 until the next power-on (RM0444 2.5).
- **Never while BOOT_OPT's state is WAITING:** the pMCU is about to write its option bytes, and a reset during that
  write can leave it unrecoverable. Every reset path in the gateware's firmware (PMCU_RESET, BOOT_KEY, the pin) reads
  BOOT_OPT first and refuses.
- The client is `gateware/firmware/recover.c`: Get, Get ID, Read Memory, the no-stretch Erase and Write Memory (BUSY
  polled), Go; it erases only the pages an image covers, never page 63 (0x0801F800, the pMCU's CAL block). Images come
  over UDP (`dctx_ecp5.py pmcu-flash FILE`) or from the flash (0x2C0000, or the golden copy at 0xFC0000).

## 8. Safe states with the pMCU blank or the FPGA unconfigured (netlist rp14, 2026-12-01)

Every line that can turn power on rests where an absent driver leaves it. Checked in the netlist
(`tools/net_check.py`, the pull-up and pull-down paths):

| Line | Driver | Rest state, and what holds it |
|---|---|---|
| `HEAT_ARM` (PA1) | pMCU | **low: 1 k (R552, new in rp14).** It feeds `THERM_N`'s pull-up (R536, 2.2 k), so with it low `THERM_N` is low and every loop's gate holds its heater off, whatever the set pins do. The firmware raises it only once it is running and has checked the TMP117s' limits |
| `HEAT1_SET`-`HEAT4_SET` | pMCU | low: 100 k at each gate's input (R548-R551, new in rp14), for a pin that floats. The ROM bootloader drives PA9 (`HEAT2_SET`) high and pulls PA10 (`HEAT3_SET`) up, which 100 k cannot beat: `HEAT_ARM` covers that |
| `FF_EN_A`, `FF_EN_B` | pMCU | low: 100 k (the flip-flops held reset) |
| `PLL_CE` | pMCU | low: 100 k (the PLL off). `PLL_SYNC`, `PLL_SYSREFREQ`, `SPI_SCK`, `SPI_MOSI` float, and do nothing with CE low and the latches below |
| `PLL_CSB`; `ATTA_LE`, `ATTB_LE` | pMCU | high: 10 k to +3V3_PLL; low: 10 k (no word is latched) |
| `REFBUF_SEL` | pMCU | open: the LMK1D1204 then disables its inputs and holds its outputs low (its Table 8-1) |
| `BAND_A_V1/V2`, `BAND_B_V1/V2` | pMCU | 100 k each way (row C for A, row D for B) |
| `THERM_N` | the TMP117s' alerts, and `HEAT_ARM` | low until `HEAT_ARM` is high (2.2 k + 1 k to ground: 0.46 V at most against the bootloader's 25-55 k pull-up on PB11). **From netlist rp16, THERM_N low also removes +5V_HEAT:** U1314 (74LVC2G14) makes `HEAT_OFF`, which drives the heater mux U1311's OV1 directly and OV2 through D1304, so the TPS2121 turns both its inputs off (docs/THERMAL.md 15). A shorted pass device is then cut too |
| `TX_EN`, `RX_SEL`, `GNSS_EN` | FPGA | low: 10 k each |
| `SD_PWR_EN`, `TRIG_OUT`, `MON_SEL` (U107) | FPGA | low: 100 k, 10 k, 10 k |
| `PMCU_BOOT0`, `WDT_KICK` | FPGA | low: 10 k each (rp13) |
| `PMCU_NRST` | FPGA (open drain) | **high: 2.2 k to +3V3 (R460, new in rp14), with 100 nF to ground at the pMCU (C460).** An unconfigured ECP5 ball pulls down with 30-150 uA, more than the STM32's own 25-55 k pull-up can hold above VIH: before rp14 a blank or reloading FPGA could hold the pMCU in reset |
| the regulators' enables | none | tied on (EN_UV to IN on each TPS7A94; the bucks' EN to their inputs); the heaters' supply is always present, so the set lines above are what keeps them off |

**What the pMCU's ROM bootloader does to its pins** (ST AN2606 Rev 71, Table 108; `datasheets/txt/an2606.txt`). It runs on
a blank chip, after `BOOT_KEY`, and when the FPGA uses `PMCU_BOOT0` (section 7):

| Pin | Net here | In the bootloader |
|---|---|---|
| PA9, PA10 | `HEAT2_SET`, `HEAT3_SET` | USART1 TX (push-pull, idle high) and RX (pull-up): both gates' set inputs high, so `HEAT_ARM` must be low |
| PB11, PB10 | `THERM_N`, `BAND_B_V1` | I2C2 SDA and SCL, open drain with pull-ups |
| PB6, PB7 | `PMCU_SCL`, `PMCU_SDA` | I2C1, open drain with pull-ups: **the bootloader answers the FPGA here at 7-bit 0x51** |
| PA2, PA3 | `DET_A_ADC`, `DET_B_ADC` | USART2 TX (high) and RX (pull-up), behind their 1 k |
| PA6, PB14 | `ADC_FTUNE`, `SNS_SDA` | the SPI MISOs, driven to 3.3 V: the sensors' bus is unusable meanwhile, and FTUNE's node is pulled through its 10 k |
| PA4, PA5, PA7, PB12, PB13, PB15 | `MON_5V`, `HEAT4_I`, `MON_2V5_CML`, `BAND_A_V1`, `SNS_SCL`, `SPI_MOSI` | pull-downs |
| PA0, PA1 | `WDT_EN`, `HEAT_ARM` | untouched: both stay low through their pull-downs (the watchdog disabled, every heater off) |
