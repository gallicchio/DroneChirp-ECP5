#!/usr/bin/env python3
"""Write the FPGA pin map into docs/INTERFACES.md from build/fpga_pins.json (gen/fpga.py), between the markers
<!-- pinmap:begin --> and <!-- pinmap:end -->, so the document cannot drift from the pin plan.

    python3 tools/pin_doc.py
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PINS = os.path.join(ROOT, "build", "fpga_pins.json")
DOC = os.path.join(ROOT, "docs", "INTERFACES.md")

GROUP = [("SDRAM", r"^SDRAM_"), ("Ethernet (RGMII, MDIO)", r"^ETH_"), ("FT2232H serial", r"^(UART|FTDI)_"),
         ("Delay chip (MC100EP196B)", r"^DLY_"), ("Pod control", r"^(TX_EN|RX_SEL|GNSS_EN|ALERT_N|PMCU_)"),
         ("Clocks and time", r"^(CLK25|P2C_CLK|PPS_)"), ("LEDs, power status, spares", r"^(LED|SPARE|PWR_|BUCK5_)"),
         ("Telemetry (docs/TELEMETRY.md)", r"^(REF_MON|TRIG_OUT|MON_SEL|IMU_)"),
         ("Storage and links (docs/TELEMETRY.md 11-13)", r"^(SD_|EMMC_|F9P[AB]_|TELEM_)"),
         ("SerDes", r"^(TX\d|RX\d|REFCLK|DCU1_)"),
         ("Flash and configuration", r"^(FLASH_|JTAG_|PROGRAMN|INITN|DONE|CFG|WDT_)")]
USE = {
    "TX_EN": "high lets the flip-flops run (with the pMCU's FF_EN); 10 k down, so an unconfigured FPGA leaves them reset",
    "RX_SEL": "RX muxes: low (10 k down) = loopback taps, high = GNSS samplers",
    "GNSS_EN": "the GNSS LNAs' LP5907 on (10 k down: off)",
    "ALERT_N": "the pMCU's open-drain alert (10 k up): read ALERT_LATCH",
    "PMCU_SCL": "I2C to the pMCU: the FPGA is the master (4.7 k up)", "PMCU_SDA": "I2C to the pMCU (4.7 k up)",
    "PMCU_NRST": "the pMCU's NRST, open drain",
    "PMCU_BOOT0": "the pMCU's PA14-BOOT0 through 1 k (10 k down at the pMCU): high across a PMCU_NRST pulse starts its ROM "
                  "bootloader (I2C on PMCU_SCL/SDA) once the option bit nBOOT_SEL is 0; leave it low or undriven otherwise",
    "WDT_KICK": "the MAX6369's WDI (10 k down): toggle it at 1 Hz or faster; 10-30 s without an edge and PROGRAMN is "
                "pulled low for 100-300 ms.  The timer is off while DONE is low",
    "PPS_GPSDO": "the GPSDO's 1PPS (SMA PPS IN, Schmitt-buffered)", "PPS_F9P": "F9P A's TIMEPULSE (J901 pin 5, JST-GH 6), buffered",
    "P2C_CLK_P": "LMK1D1204 OUT1, 312.5 MHz LVDS (AC-coupled, terminated 2 x 49.9 ohm at 1.1 V)", "P2C_CLK_N": "",
    "CLK25": "25 MHz oscillator: LiteX's system PLL",
    "DLY_LEN": "delay latch (ECL, through a 2.2 k / 1 k / 1.5 k network): low transparent, high hold",
    "DLY_SETMIN": "minimum delay (ECL network)", "DLY_SETMAX": "maximum delay (ECL network)",
    "DLY_FTUNE": "optional PWM trim of FTUNE (its 4.7 k is DNP)",
    "TX0_P": "DCU0 ch0 TX -> flip-flop A (100 nF at the flip-flop)", "TX1_P": "DCU0 ch1 TX -> flip-flop B",
    "RX0_P": "DCU0 ch0 RX <- RX mux U711 (100 nF; 1 k bias at the mux)", "RX1_P": "DCU0 ch1 RX <- RX mux U811",
    "REFCLK_P": "DCU0 REFCLK <- LMK1D1204 OUT0, 312.5 MHz (x16 = 5 Gb/s)",
    "REFCLK1_P": "DCU1 REFCLK <- LMK1D1204 OUT3 (DCU1 may also share DCU0's)",
    "TX2_P": "DCU1 ch0 TX -> MMCX J1003/J1004 (100 nF), a test port",
    "DCU1_CH1_RX_P": "unused channel: RX grounded (TN-02038 3.8)", "DCU1_CH1_TX_P": "unused channel: TX open",
    "FLASH_SCK": "CCLK, through 33 ohm (USRMCLK in the gateware)", "UART_RX": "from the FT2232H's BDBUS0 (TXD)",
    "UART_TX": "to the FT2232H's BDBUS1 (RXD)", "FTDI_RTS_N": "BDBUS2, an input", "FTDI_DTR_N": "BDBUS4, an input",
    "BUCK5_PG": "the LM76005's power good (56 k over 100 k from its own 5 V): high = the drone's 5 V buck is up and in regulation",
    "REF_MON_P": "the LTC6957-1's OUT2: the GPSDO reference (10 MHz), LVPECL AC-coupled, 2 x 49.9 ohm at 1.1 V on the board; count it (item 1)",
    "REF_MON_N": "",
    "TRIG_OUT": "TRIG OUT (item 8): through a 74LVC2G17 and 2 x 68 ohm to an MMCX; 10 k down",
    "MON_SEL": "the fifth sampler's input (item 10; PE42540 V1): low (10 k down) = channel A's post-filter tap, high = channel B",
    "IMU_INT1": "the LSM6DSO's INT1 (push-pull, active high by default): data ready, to time-stamp against PPS",
    "IMU_INT2": "the LSM6DSO's INT2",
    "RX2_P": "DCU1 ch0 RX <- the fifth sampler (U1403) Q, 100 nF (item 10)",
    "SD_CLK": "microSD CLK, 50 MHz (high speed): 33 ohm at the FPGA", "SD_CMD": "microSD CMD: 22 ohm, 47 k up to SD_VDD",
    "SD_D0": "microSD DAT0-3: 22 ohm each, 47 k up to SD_VDD; match CLK, CMD and DAT within a few mm",
    "SD_CD_N": "the socket's card-detect switch: low with a card in (10 k up)",
    "SD_PWR_EN": "the card's power switch (TPS22918): high = on; 100 k down (off while unconfigured)",
    "EMMC_CLK": "eMMC CLK, 52 MHz (HS52): 33 ohm at the FPGA", "EMMC_CMD": "eMMC CMD: 22 ohm, 10 k up",
    "EMMC_D0": "eMMC DAT0-7: 22 ohm each, 47 k up; 4-bit at first (DAT0-3), 8-bit routed", "EMMC_RST_N": "eMMC hardware reset: 22 ohm, 47 k up (low resets once RST_n_ENABLE is set)",
    "F9PA_SDA": "F9P A's Qwiic I2C (J901) through a TCA9511A hot-swap buffer: open drain, 2.2 k up, 100 kHz", "F9PA_SCL": "F9P A's I2C clock, open drain",
    "F9PB_SDA": "F9P B's Qwiic I2C (J902) through a TCA9511A hot-swap buffer", "F9PB_SCL": "F9P B's I2C clock, open drain",
    "F9PA_READY": "F9P A's hot-swap buffer (TCA9511A) READY: high = connected (its F9P powered, start-up done)", "F9PB_READY": "F9P B's hot-swap buffer (TCA9511A) READY",
    "PPS_F9P_B": "F9P B's TIMEPULSE (J902 pin 5), buffered as PPS_F9P",
    "TELEM_RX": "the Cube's TELEM pin 2 (its TX), buffered", "TELEM_TX": "to the Cube's TELEM pin 3 (its RX), buffered",
    "TELEM_CTS": "the Cube's TELEM pin 5 (its RTS), buffered; low = clear to send", "TELEM_RTS": "to the Cube's TELEM pin 4 (its CTS), buffered",
    "PWR_ST": "the TPS2121's ST (10 k up): which source feeds +5V (the drone's buck or USB-C)",
    "PROGRAMN": "4.7 k up; the PROG button and the FT2232H's ADBUS7 (1 k) pull it low",
    "DONE": "4.7 k up; the DONE LED, the FT2232H's ADBUS5", "INITN": "4.7 k up; the FT2232H's ADBUS6",
}


def table(j):
    sig = j["signals"]
    out = ["| Group | Signal | Ball | Bank | Pad / dual function | Dir | Use |", "|---|---|---|---|---|---|---|"]
    done = set()
    for gname, rx in GROUP:
        for s in sorted((s for s in sig if re.match(rx, s) and s not in done),
                        key=lambda s: (re.sub(r"\d+", lambda m: "%03d" % int(m.group()), s))):
            d = sig[s]
            pad = d["pad"] + ("/" + d["dual"] if d["dual"] not in ("", "-") else "")
            out.append("| %s | `%s` | %s | %s | %s | %s | %s |" % (gname, s, d["ball"], d["bank"], pad, d["direction"], USE.get(s, "")))
            done.add(s)
    left = sorted(set(sig) - done)
    assert not left, left
    return "\n".join(out)


def main():
    j = json.load(open(PINS))
    doc = open(DOC).read()
    a, b = "<!-- pinmap:begin -->", "<!-- pinmap:end -->"
    i, k = doc.index(a) + len(a), doc.index(b)
    doc = doc[:i] + "\n" + table(j) + "\n" + doc[k:]
    open(DOC, "w").write(doc)
    print("docs/INTERFACES.md: %d signals in the pin map" % len(j["signals"]))


if __name__ == "__main__":
    sys.exit(main())
