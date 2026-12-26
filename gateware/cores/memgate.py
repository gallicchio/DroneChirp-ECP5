"""The memories on the DCU's clock are read only while that clock is good.

Why: on 2026-12-25 the pod's gateware (DroneChirp-TXR gateware/bringup/brain1_bare/RESULTS.md, section 2) ran on a real
Zynq-7012S.  Its pattern block RAMs were read on the transceivers' word clocks with the read enable always on, and 1 in 20 to 1 in
2400 transmitter resets left wrong bits in a stored pattern until it was written again.  With the enable off before the
reset: 0 in 48,576.  (What was hit there was read on the receivers' recovered clock.)  Nobody has seen this on an ECP5.
Lattice's timing data give the EBR a shortest clock pulse and a setup time for address and enable; a reset of the TX PLL keeps neither.  The danger is possible, not proven (README section 20).

The order of things, made by two others and carried out here:
  * dcu_raw.py DCUInit, for every restart of the DCU: `open` falls, T_SHUT sys clocks, the resets, the lock, the PCS, the
    serializers' sync, `open` rises, T_SHUT clocks, tx_ready.
  * soc.py CRG, for a reset of the whole SoC (it resets the DCU too): `shut` rises, 64 sys clocks, the reset.
MemGate takes `open` into the read clock's domain:
  * two flip-flops, so the enable moves only at an edge of the read clock and meets the EBR's setup time;
  * their asynchronous clear is `kill`, high while the DCU is in reset.  If the clock had stopped before the enable could
    fall, the clock's first edges after it returns still find the enable low.
"""
from migen import *
from litex.gen import LiteXModule


class MemGate(LiteXModule):
    """open, kill: sys domain, both straight from flip-flops.  en[i]: the read enables in `cd`, `copies` flip-flops
    with the same value, to keep each one's fan-out and wires short."""
    def __init__(self, cd="dp", copies=1):
        self.open = Signal()
        self.kill = Signal(reset=1)
        self.en = [Signal(name=f"mem_en{i}") for i in range(copies)]
        meta = Signal()
        def ff(d, q):
            return Instance("FD1S3DX", i_D=d, i_CK=ClockSignal(cd), i_CD=self.kill, o_Q=q)     # cleared at power-up
        self.specials += [ff(self.open, meta)] + [ff(meta, e) for e in self.en]
