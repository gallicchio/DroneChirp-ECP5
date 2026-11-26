"""The Ethernet sheet: an RTL8211FI-CG gigabit PHY on RGMII and an RJ45 with its magnetics (Hanrun HR911130A).  Ported
from ECP5-2ADC-2DAC's gen/sheet_eth.py (whose PHY and RGMII worked on its rev A: 858 Mbit/s, no packet lost), with an
integrated-magnetics jack in place of its G2406S and plain jack.  References 11xx.

Straps (Realtek's data sheet, 7.8; sampled at reset, while the FPGA may still be configuring with its I/O pulled down,
so every strap that must read 1 has its own 4.7 k, CLAUDE_PCB.md section 4):
  * RXD3/PHYAD0 = 1 (4.7 k up): PHY address 1 (as on ECP5-2ADC-2DAC).
  * RXD1/TXDLY = 1 and RXD0/RXDLY = 1 (4.7 k up): both 2 ns RGMII delays inside the PHY.
  * LED0/CFG_EXT = 1 (4.7 k up: the I/O pads on an external 3.3 V at DVDD_RG); LED1/CFG_LDO0 = 0 and LED2/CFG_LDO1 = 0
    (4.7 k down): 3.3 V pads.  LED1 and LED2 drive the jack's two LEDs (active high, through 1 k).
22 ohm in series on every RGMII line, at its driver: TX's at the FPGA end in layout (drawn here beside the label), RX's
at the PHY.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import part, note, title, pin_to, pins_to
from sch_gnss import Grid, two


def build(S):
    U.begin(S, ref_base=1100)
    title(20, 18, "Ethernet: RTL8211FI-CG gigabit PHY (RGMII, 3.3 V) and an RJ45 with magnetics", size=3.0)
    u = part("RTL8211F", "U1101", 121.92, 152.4)
    U.pins_to_bars(u, "RTL8211F", {
        "MDIP0": "MDI0_P", "MDIN0": "MDI0_N", "MDIP1": "MDI1_P", "MDIN1": "MDI1_N", "MDIP2": "MDI2_P", "MDIN2": "MDI2_N",
        "MDIP3": "MDI3_P", "MDIN3": "MDI3_N", "AVDD10": "+1V0_PHY", "DVDD10": "+1V0_PHY", "AVDD33": "+3V3_ETH",
        "DVDD33": "+3V3_ETH", "DVDD_RG": "+3V3_ETH", "REG_OUT": "PHY_REG_OUT", "PHYRSTB": "PHY_RST_N", "MDC": "ETH_MDC",
        "MDIO": "ETH_MDIO", "TXD3": "PHY_TXD3", "TXD2": "PHY_TXD2", "TXD1": "PHY_TXD1", "TXD0": "PHY_TXD0",
        "TXCTL": "PHY_TX_CTL", "TXC": "PHY_TXC", "RXD3/PHYAD0": "PHY_RXD3", "RXD2/PLLOFF": "PHY_RXD2",
        "RXD1/TXDLY": "PHY_RXD1", "RXD0/RXDLY": "PHY_RXD0", "RXCTL/PHYAD2": "PHY_RX_CTL", "RXC/PHYAD1": "PHY_RXC",
        "INTB/PMEB": "ETH_INT_N", "LED0/CFG_EXT": "PHY_LED0", "LED1/CFG_LDO0": "PHY_LED1", "LED2/CFG_LDO1": "PHY_LED2",
        "CLKOUT": "NC", "XTAL_IN": "PHY_XI", "XTAL_OUT": "PHY_XO", "RSET": "PHY_RSET", "GND": "GND"})
    jk = part("HR911130A", "J1101", 297.18, 152.4, value="RJ45 GbE")
    g = Grid(398.78, 60.96, 6)
    pins_to(jk, "HR911130A", {"MDI0+": "MDI0_P", "MDI0-": "MDI0_N", "MDI1+": "MDI1_P", "MDI1-": "MDI1_N",
                              "MDI2+": "MDI2_P", "MDI2-": "MDI2_N", "MDI3+": "MDI3_P", "MDI3-": "MDI3_N", "TCT": "ETH_TCT",
                              "BS": "GND", "LEDG_A": "ETH_LEDG_A", "LEDG_K": "GND", "LEDY_A": "ETH_LEDY_A", "LEDY_K": "GND",
                              "SHIELD": "GND"})
    g.row()
    # RGMII: 22 ohm a line
    for a, b in (("ETH_TXC", "PHY_TXC"), ("ETH_TX_CTL", "PHY_TX_CTL"), ("ETH_TXD0", "PHY_TXD0"), ("ETH_TXD1", "PHY_TXD1"),
                 ("ETH_TXD2", "PHY_TXD2"), ("ETH_TXD3", "PHY_TXD3"), ("PHY_RXC", "ETH_RXC"), ("PHY_RX_CTL", "ETH_RX_CTL"),
                 ("PHY_RXD0", "ETH_RXD0"), ("PHY_RXD1", "ETH_RXD1"), ("PHY_RXD2", "ETH_RXD2"), ("PHY_RXD3", "ETH_RXD3")):
        two(g, "R 22", U.nref("R"), a, b)
    g.row()
    # straps, management pulls, reset
    for net, to in (("PHY_RXD3", "+3V3_ETH"), ("PHY_RXD1", "+3V3_ETH"), ("PHY_RXD0", "+3V3_ETH"), ("PHY_LED0", "+3V3_ETH"),
                    ("PHY_LED1", "GND"), ("PHY_LED2", "GND"), ("ETH_MDIO", "+3V3_ETH"), ("ETH_INT_N", "+3V3_ETH")):
        two(g, "R 4.7k", U.nref("R"), net, to)
    two(g, "R 330", U.nref("R"), "ETH_RST_N", "PHY_RST_N")
    two(g, "R 4.7k", U.nref("R"), "PHY_RST_N", "+3V3_ETH")
    two(g, "C 1uF", U.nref("C"), "PHY_RST_N", "GND")
    two(g, "R 1k", U.nref("R"), "PHY_LED1", "ETH_LEDY_A")
    two(g, "R 1k", U.nref("R"), "PHY_LED2", "ETH_LEDG_A")
    two(g, "C 100nF", U.nref("C"), "ETH_TCT", "GND")
    g.row()
    # crystal, RSET, the 1.0 V switcher's inductor
    x, y = g.at(2)
    xt = part("XTAL25", "Y1101", x, y, value="25MHz")
    pins_to(xt, "XTAL25", {"1": "PHY_XI", "3": "PHY_XO", "G": "GND"})
    two(g, "C 18pF", U.nref("C"), "PHY_XI", "GND")
    two(g, "C 18pF", U.nref("C"), "PHY_XO", "GND")
    two(g, "R 2.49k", U.nref("R"), "PHY_RSET", "GND")
    two(g, "L2U2", "L1101", "PHY_REG_OUT", "+1V0_PHY")
    g.row()
    # supplies
    x, y = g.at()
    U.bead(x, y, "FB600", "FB1101", "+3V3", "+3V3_ETH")
    from sch_power import pflag
    pflag(g, "+3V3_ETH")
    pflag(g, "+1V0_PHY")
    for c in ["C 10uF", "C 10uF", "C 100nF", "C 100nF", "C 100nF", "C 100nF"]:
        two(g, c, U.nref("C"), "+3V3_ETH", "GND")
    for c in ["C 10uF", "C 100nF", "C 100nF", "C 100nF", "C 100nF"]:
        two(g, c, U.nref("C"), "+1V0_PHY", "GND")
    g.row()
    for net, shape in (("ETH_TXC", "input"), ("ETH_TX_CTL", "input"), ("ETH_TXD0", "input"), ("ETH_TXD1", "input"),
                       ("ETH_TXD2", "input"), ("ETH_TXD3", "input"), ("ETH_RXC", "output"), ("ETH_RX_CTL", "output"),
                       ("ETH_RXD0", "output"), ("ETH_RXD1", "output"), ("ETH_RXD2", "output"), ("ETH_RXD3", "output"),
                       ("ETH_MDC", "input"), ("ETH_MDIO", "bidirectional"), ("ETH_RST_N", "input"), ("ETH_INT_N", "output")):
        x, y = g.at()
        U.W((x - 10.16, y), (x + 5.08, y))
        U.label(x - 10.16, y, net)
        U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)
    g.row()
    note(30.48, max(g.bottom(), 230) + 2, "RTL8211FI-CG (industrial, -40 to +85 C).  +3V3_ETH is +3V3 through a 600 ohm bead: "
         "AVDD33 x2, DVDD33 and DVDD_RG, 10 uF + 100 nF a pin (Realtek 9.x: the switcher's input caps within 5 mm of "
         "DVDD33).  REG_OUT through 2.2 uH (a power inductor: 600 mA) is +1V0_PHY for DVDD10 and AVDD10 x3 only.  RSET "
         "2.49 k 1 %.  25 MHz crystal, 18 pF loads.  Reset: 330 ohm from the FPGA, 4.7 k up and 1 uF: about 5 ms after "
         "power even with the FPGA unconfigured.  The jack (HR911130A) holds the magnetics, the line side's Bob Smith "
         "termination (to pin 10, grounded here) and two LEDs: yellow = LED1 (100M), green = LED2 (1000M).  The chip-side "
         "centre taps (pin 1, joined inside) get 100 nF to ground: the RTL8211F's MDI is a voltage-mode driver (no "
         "centre-tap supply).", cols=90)
