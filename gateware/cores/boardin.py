"""The board's slow inputs that the FPGA sees (the coordinator, 2026-11-25; docs/INTERFACES.md):
  IMU_INT1/2   the LSM6DSO's interrupts (push-pull, active high: data ready or an event).  Each rising edge is
               time-stamped on the PPS timebase (the dp count, 8 ns, the same count the PPS registers and the
               pattern start use) and counted: `imuN_stamp` is the count at the last edge, `counts` the edges so far.
               Synchronised into dp (two flip-flops): the stamp is 16-24 ns after the pin, a fixed delay.
  BUCK5_PG     the LM76005's power good: 1 = the drone's 5 V buck is up (on USB power alone it is 0).
`levels`: [0] BUCK5_PG, [1] IMU_INT1, [2] IMU_INT2 (as sampled), [8] the IMU pins exist, [9] BUCK5_PG exists.
The stamps change in dp and cross by MultiReg: read `counts`, the stamp, then `counts` again, and retry if it moved.
"""
from migen import *
from migen.genlib.cdc import MultiReg
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStatus


class BoardInputs(LiteXModule):
    def __init__(self, imu_pads, buck5_pg, count):
        self._levels = CSRStatus(16, description="[0] BUCK5_PG, [1] IMU_INT1, [2] IMU_INT2; [8] IMU pins built, "
                                                 "[9] BUCK5_PG built.")
        self._counts = CSRStatus(32, description="[15:0] IMU_INT1 rising edges, [31:16] IMU_INT2's (mod 65536).")
        lv = Signal(3)
        if buck5_pg is not None:
            self.specials += MultiReg(buck5_pg, lv[0])
        if imu_pads is not None:
            pins = Signal(2)
            self.specials += MultiReg(imu_pads, pins, "dp")
            self.specials += MultiReg(pins, lv[1:3])
            cnt = Signal(32)
            for i in range(2):
                st = CSRStatus(48, name=f"imu{i}_stamp", description=f"IMU_INT{i + 1}: the dp count at its last "
                                                                       "rising edge.")
                setattr(self, f"_imu{i}_stamp", st)
                prev = Signal()
                stamp = Signal(48)
                self.sync.dp += [prev.eq(pins[i]),
                                 If(pins[i] & ~prev, stamp.eq(count), cnt[16 * i:16 * i + 16].eq(cnt[16 * i:16 * i + 16] + 1))]
                self.specials += MultiReg(stamp, st.status)
            self.specials += MultiReg(cnt, self._counts.status)
        self.comb += self._levels.status.eq(Cat(lv, Replicate(0, 5), imu_pads is not None, buck5_pg is not None))
