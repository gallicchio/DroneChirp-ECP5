#!/usr/bin/env python3
"""Write the ORIGINAL provisional pin plan (build/history/pins_provisional_original_2026-11-25.json): a pin plan on
the real CABGA381 package, for building and timing the gateware before the board agent's pin plan existed.  (Since
2026-11-26 gateware/pins_provisional.json is a copy of the board's build/fpga_pins.json instead.)

The file has the schema of the board generator's build/fpga_pins.json ({"part", "assign": {NET: ball}}), and the
net names follow ECP5-2ADC-2DAC's (ETH_*, SDRAM_*, FLASH_*, UART_*, LED*, CLK_TCXO), so the real plan replaces it by
changing one line of gateware/pinmap.py (PIN_FILE).

Rules it keeps, each a property the real plan must keep too (pinmap.py checks them on any plan):
  * every ball is a user I/O on BOTH the LFE5UM5G-45F and the -25F in CABGA381 (the footprint takes either);
  * clock inputs (CLK_TCXO, ETH_RXC, REFCLK_FAB_P/N) sit on PCLK pins; REFCLK_FAB is LVDS, so a left/right bank
    (2, 3, 6, 7: TN-02032 4.11.6) on a true/complement PCLK pair;
  * nothing but the SPI flash uses bank 8 (sysCONFIG), whose dual-purpose pins must stay free during configuration;
  * the flash is on the sysCONFIG pins (CSSPIN, MOSI/IO0, MISO/IO1, IO2, IO3; CCLK through USRMCLK).
Source: Lattice's ECP5UM5G-45Pinout.csv and ECP5UM5G-25Pinout.csv (datasheets/lattice/).
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
ROOT = os.path.normpath(os.path.join(GW, ".."))
DS = [os.path.join(ROOT, "datasheets", "lattice"), os.path.expanduser("~/OpticsPCBs/IcepiZeroADCDAC/datasheets")]


def load(name, col="CABGA381"):
    for d in DS:
        fn = os.path.join(d, name)
        if os.path.exists(fn):
            break
    else:
        sys.exit(f"{name} not found in {DS}")
    rows = list(csv.reader(open(fn)))
    hdr = [i for i, r in enumerate(rows) if r and r[0] == "PAD"][0]
    ci = rows[hdr].index(col)
    out = {}
    for r in rows[hdr + 1:]:
        if len(r) > ci and r[ci] not in ("-", ""):
            out[r[ci]] = dict(func=r[1], bank=r[2], dual=r[3], diff=r[4])
    return out


def user_io(pins):
    return {b for b, p in pins.items() if p["bank"] in list("012367") and p["func"][:2] in ("PT", "PB", "PL", "PR")}


def main():
    p45, p25 = load("ECP5UM5G-45Pinout.csv"), load("ECP5UM5G-25Pinout.csv")
    common = user_io(p45) & user_io(p25)
    clockish = {b for b in common if any(k in p45[b]["dual"] for k in ("PCLK", "GPLL"))}
    free = {bank: sorted((b for b in common - clockish if p45[b]["bank"] == bank),
                         key=lambda b: (b[0], int(b[1:]))) for bank in "012367"}
    assign = {}

    def take(bank, nets):
        for n in nets:
            if not free[bank]:
                sys.exit(f"bank {bank} is full at {n}")
            assign[n] = free[bank].pop(0)

    # Clocks on PCLK pins (common to both dies; the CSV's dual function is the same on both).
    for net, ball in [("CLK25", "G2"),          # PCLKT6_1: 25 MHz oscillator
                      ("ETH_RXC", "F2"),           # PCLKT7_0: the RTL8211F's RXC
                      ("P2C_CLK_P", "H2"),      # PCLKT6_0 / PCLKC6_0: LMK1D1204 OUT1, LVDS
                      ("P2C_CLK_N", "G1")]:
        assert ball in clockish and "PCLK" in p45[ball]["dual"] and "PCLK" in p25[ball]["dual"], ball
        assign[net] = ball
    assert p45["H2"]["diff"].startswith("True_OF") and p45["G1"]["diff"] == "Comp_OF_" + p45["H2"]["func"]
    # SPI flash on the sysCONFIG pins (bank 8): fixed by the package.
    cfg = {"FLASH_CS_N": "HOLDN/DI/BUSY/CSSPIN/CEN", "FLASH_IO0": "D0/MOSI/IO0", "FLASH_IO1": "D1/MISO/IO1",
           "FLASH_IO2": "D2/IO2", "FLASH_IO3": "D3/IO3"}
    for net, dual in cfg.items():
        ball = [b for b, p in p45.items() if p["dual"] == dual][0]
        assert p25[ball]["dual"] == dual
        assign[net] = ball
    assign["FLASH_SCK"] = [b for b, p in p45.items() if p["func"] == "CCLK"][0]          # through USRMCLK

    sdram = ([f"SDRAM_A{i}" for i in range(13)] + ["SDRAM_BA0", "SDRAM_BA1"] +
             [f"SDRAM_DQ{i}" for i in range(16)] +
             ["SDRAM_DQML", "SDRAM_DQMH", "SDRAM_WE_N", "SDRAM_RAS_N", "SDRAM_CAS_N", "SDRAM_CS_N",
              "SDRAM_CKE", "SDRAM_CLK"])
    take("0", sdram[:len(free["0"])])
    take("1", [n for n in sdram if n not in assign])
    eth = (["ETH_TXC", "ETH_TX_CTL"] + [f"ETH_TXD{i}" for i in range(4)] + ["ETH_RX_CTL"] +
           [f"ETH_RXD{i}" for i in range(4)] + ["ETH_MDC", "ETH_MDIO", "ETH_RST_N", "ETH_INT_N"])
    take("7", eth + ["UART_TX", "UART_RX", "FTDI_RTS", "FTDI_DTR", "LED0", "LED1", "LED2", "LED3"])
    take("6", ["PMCU_SCL", "PMCU_SDA", "PMCU_NRST", "PWR_ST"])
    # The pod's S lines and the timing inputs, and the MC100EP196B delay word, beside the SerDes (bank 3: the
    # lower right side, nearest DCU0).
    take("3", ["TX_EN", "RX_SEL", "GNSS_EN", "ALERT_N", "PPS_GPSDO", "PPS_F9P"] +
              [f"DLY_D{i}" for i in range(10)] + ["DLY_LEN", "DLY_SETMIN", "DLY_SETMAX", "DLY_FTUNE"])
    take("2", ["SPARE3_0", "SPARE3_1"])                    # scope test points: pattern-start marker, PPS as sampled

    assert len(set(assign.values())) == len(assign), "a ball is used twice"
    out = {
        "part": "LFE5UM5G-45F-8BG381C",
        "note": "PROVISIONAL pin plan written by gateware/tools/make_provisional_pins.py from Lattice's pinout CSVs; "
                "every ball is a user I/O on both the 45F and the 25F. Replace with the board's build/fpga_pins.json "
                "(gateware/pinmap.py, PIN_FILE).",
        "assign": dict(sorted(assign.items())),
        "serdes": {"DCU0_CH0_TX": "W4/W5", "DCU0_CH0_RX": "Y5/Y6", "DCU0_CH1_TX": "W8/W9", "DCU0_CH1_RX": "Y7/Y8",
                   "REFCLK_D0": "Y11/Y12", "DCU1_CH0_TX": "W13/W14 (45F only)", "DCU1_CH0_RX": "Y14/Y15 (45F only)"},
    }
    fn = os.path.join(GW, "build", "history", "pins_provisional_original_2026-11-25.json")   # (not the live copy)
    json.dump(out, open(fn, "w"), indent=1)
    banks = {}
    for n, b in assign.items():
        banks.setdefault(p45[b]["bank"], []).append(n)
    for k in sorted(banks):
        print(f"bank {k}: {len(banks[k]):2d} nets")
    print(f"wrote {os.path.relpath(fn, ROOT)}: {len(assign)} nets")


if __name__ == "__main__":
    main()
