"""WDT_KICK: the kicker for the configuration watchdog (sys domain).

U1004, a MAX6369, pulls PROGRAMN low for 100-300 ms when its WDI (WDT_KICK, ball V1) has no edge for 10-30 s, and the
ECP5 then reloads from the flash (docs/INTERFACES.md 7, docs/RECOVERY.md).  Since rp15 it runs only while DONE and the
pMCU's WDT_EN are both high (SET2 = DONE AND WDT_EN): then a 10-30 s start-up delay in which edges are ignored, then
the 10-30 s time-out.  WDT_EN comes from the pMCU's CONTROL[13], armed at power-up by its stored flag CAL_WDT_ARM.

The kicker toggles the pin every `half` cycles (125 ms at 62.5 MHz: 4 Hz, "1 Hz or faster") only while it holds a
lease, and the lease is the CPU's to renew:
  * at reset (configuration, or the SoC's own reset) a boot grace of `grace` cycles (60 s): the BIOS, the firmware's
    DHCP (about 10 s), the pMCU's PLL (up to 5 s) and the DCU (up to 3 s) all come before the firmware's main loop;
  * a write of KICK_KEY to `kick` gives a lease of `lease` cycles (2.1 s) from now and ends the boot grace.  The
    firmware writes it from its main loop every 100 ms, and from loops that run longer (firmware/recover.c);
  * a write of STOP_KEY stops the kicks until the next reset (bring-up's watchdog test: the FPGA reloads 10-30 s later,
    if the watchdog is armed).  Any other value is ignored, and counted.
So a CPU that hangs stops the kicks within one lease, and the MAX6369 reloads the FPGA 10-30 s later; a CPU that never
reaches its main loop stops them at the end of the grace.  `free_run` (the test builds without a CPU,
tools/dcu_smoke.py) toggles for ever: no CPU, so nothing to watch.

status: [0] the pin, [1] toggling now, [2] no lease since reset (with [1]: the boot grace is running; without: it ran
out with no kick), [3] stopped, [4] free-running, [15:8] other values written (wraps), [31:16] leases given (wraps).
"""
from migen import *
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStorage, CSRStatus, CSRField

KICK_KEY = 0x4B49434B        # "KICK"
STOP_KEY = 0x53544F50        # "STOP"


def cycles(sys_clk_freq, lease_s=2.147, grace_s=60.0, toggle_hz=4.0):
    """The kicker's three times in sys cycles (the SoC's: 62.5 MHz)."""
    return dict(lease=int(lease_s * sys_clk_freq), grace=int(grace_s * sys_clk_freq),
                half=int(sys_clk_freq / (2 * toggle_hz)))


class WdtKicker(LiteXModule):
    def __init__(self, pad, lease, grace, half, free_run=False, wr=None):
        """pad: WDT_KICK (or None).  lease, grace, half: cycles (cycles() above).  wr: (strobe, data) to drive the
        kick register from, instead of the CSR (the testbench, sim/run_wdt.py)."""
        assert 0 < lease < 2**32 and 0 < grace < 2**32 and 0 < half < 2**32
        self.out = Signal()
        if wr is None:
            self.kick = CSRStorage(32, name="kick", description=f"Write 0x{KICK_KEY:08X} (\"KICK\") at least every "
                                   f"{lease} cycles to keep WDT_KICK toggling; 0x{STOP_KEY:08X} (\"STOP\") stops it "
                                   "until the next reset.  Other values are ignored (status[15:8] counts them).")
            self.status = CSRStatus(fields=[
                CSRField("pin", size=1, description="WDT_KICK now."),
                CSRField("toggling", size=1, offset=1, description="Holding a lease (or the boot grace): toggling."),
                CSRField("grace", size=1, offset=2, description="No lease written since reset: with [1], the boot "
                         "grace is running; without, it ran out with no kick (the firmware never reached its loop)."),
                CSRField("stopped", size=1, offset=3, description="STOP written: no kicks until the next reset."),
                CSRField("free_run", size=1, offset=4, description="Built without a CPU to watch: toggles for ever."),
                CSRField("bad", size=8, offset=8, description="Writes of any other value (wraps)."),
                CSRField("leases", size=16, offset=16, description="Leases given (wraps)."),
            ])
            strobe, data = self.kick.re, self.kick.storage
        else:
            strobe, data = wr
            self.status_word = Signal(32)
        left = Signal(32, reset=grace)        # cycles of toggling left
        grace_f = Signal(reset=1)
        stopped = Signal()
        div = Signal(max=half + 1)
        pin = Signal()
        bad = Signal(8)
        leases = Signal(16)
        toggling = Signal()
        self.comb += toggling.eq(free_run | (~stopped & (left != 0)))
        self.sync += [
            If(strobe & (data == KICK_KEY),
                left.eq(lease), grace_f.eq(0), leases.eq(leases + 1)
            ).Elif(strobe & (data == STOP_KEY),
                stopped.eq(1), left.eq(0), grace_f.eq(0)
            ).Else(
                If(strobe, bad.eq(bad + 1)),
                If(left != 0, left.eq(left - 1))
            ),
            If(toggling,
                If(div == 0, div.eq(half - 1), pin.eq(~pin)).Else(div.eq(div - 1))
            ),
        ]
        self.comb += self.out.eq(pin)
        if pad is not None:
            self.comb += pad.eq(pin)
        vals = dict(pin=pin, toggling=toggling, grace=grace_f, stopped=stopped,
                    free_run=Constant(1 if free_run else 0, 1), bad=bad, leases=leases)
        if wr is None:
            self.comb += [getattr(self.status.fields, k).eq(v) for k, v in vals.items()]
        else:
            self.comb += self.status_word.eq(Cat(pin, toggling, grace_f, stopped, vals["free_run"], Constant(0, 3),
                                                 bad, leases))
