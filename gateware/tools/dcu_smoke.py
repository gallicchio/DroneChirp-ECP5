#!/usr/bin/env python3
"""A minimal design to check the open toolchain on the DCU before the SoC: both channels of DCU0 raw at 5 Gb/s
(312.5 MHz x16 from REFCLKP/N_D0), CLKDIVF to 125 MHz, a PRBS-7 word stream out of each lane, the received words
folded into the LEDs.  Builds with yosys/nextpnr-ecp5/ecppack; prints Fmax per clock and the global clocks.

    . ./env.sh && $PYTHON tools/dcu_smoke.py [--linerate 5e9 --refclk 312.5e6] [--device 45F]
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from migen import *
from litex.gen import LiteXModule
from litex.soc.cores.clock import ECP5PLL
from litex.soc.cores.prbs import PRBS7Generator

import dc_platform as board
from dcu_raw import DCURawDual


class Top(LiteXModule):
    def __init__(self, platform, linerate, refclk_freq):
        self.cd_sys = ClockDomain()
        self.pll = pll = ECP5PLL()
        pll.register_clkin(platform.request("clk25"), 25e6)
        pll.create_clkout(self.cd_sys, 62.5e6)
        rc = platform.request("serdes_refclk")
        refclk = Signal()
        self.specials.extref0 = Instance("EXTREFB", i_REFCLKP=rc.p, i_REFCLKN=rc.n, o_REFCLKO=refclk,
            p_REFCK_PWDNB="0b1", p_REFCK_RTERM="0b1", p_REFCK_DCBIAS_EN="0b1")
        self.extref0.attr.add(("LOC", "EXTREF0"))
        tx = [platform.request("serdes_tx0"), platform.request("serdes_tx1")]
        rx = [platform.request("serdes_rx0"), platform.request("serdes_rx1")]
        self.dcu = dcu = DCURawDual(platform, refclk, refclk_freq, linerate, tx, rx)
        leds = Cat(*[platform.request("user_led", i) for i in range(4)])
        acc = Signal(4)
        for ch in range(2):
            g = ClockDomainsRenamer("dp")(PRBS7Generator(40))
            setattr(self.submodules, f"prbs{ch}", g)
            self.comb += dcu.tx_data[ch].eq(g.o)
        x = Signal(40)
        self.sync.dp += [x.eq(dcu.rx_data[0] ^ dcu.rx_data[1]), acc.eq(acc ^ x[:4] ^ x[4:8] ^ x[36:40])]
        self.comb += leds.eq(Cat(dcu.init.tx_ready, acc[1:]))
        # WDT_KICK in every bitstream (docs/INTERFACES.md 7): no CPU here, so it toggles for ever (cores/wdt.py)
        from cores.wdt import WdtKicker, cycles
        self.wdt = WdtKicker(platform.request("wdt_kick"), free_run=True, **cycles(62.5e6))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--linerate", type=float, default=5e9)
    p.add_argument("--refclk", type=float, default=312.5e6)
    p.add_argument("--device", default="45F")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    plat = board.Platform(a.device)
    top = Top(plat, a.linerate, a.refclk)
    out = os.path.join(HERE, "..", "build", f"dcu_smoke_{a.device}_{a.linerate/1e9:g}g")
    plat.build(top, build_dir=out, build_name="dcu_smoke", seed=a.seed)


if __name__ == "__main__":
    main()
