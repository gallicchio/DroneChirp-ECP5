#!/usr/bin/env python3
"""Resources of each core on its own (Yosys synth_ecp5, no place and route), for the report: what the 45F's and the
25F's LUTs go to.  Writes docs/CORE_SIZES.md.     . ./env.sh && $PYTHON tools/core_sizes.py
"""
import os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
OUT = os.path.join(GW, "build", "core_sizes")


def cores():
    from migen import Module, Signal
    from cores.patplayer import PatternPlayer
    from cores.lagchk import LagChecker
    from cores.capture import CaptureLane, Packer
    from cores.ddc import DDC
    from cores.timing import Timebase
    from liteiclink.serdes.serdes_ecp5 import SerDesECP5TXGearbox, SerDesECP5RXGearbox
    from litedram.common import LiteDRAMNativePort

    def wrap(m, sigs):
        """A module whose every port is registered in and out, so Yosys keeps the logic."""
        return m, sigs
    out = {}
    p = PatternPlayer(10240)
    out["pattern player (one lane, 10240 words)"] = (p, {p.k, p.r, p.q0, p.s0, p.start, p.stop, p.enable, p.source,
        p.prbs_config, p.fixed, p.we, p.adr, p.dat_w, p.dat_r, p.out, p.running, p.pos, p.wrap})
    l = LagChecker()
    out["loopback lag checker (one lane)"] = (l, {l.tx, l.rx, l.enable, l.restart, l.clear, l.state, l.inverted, l.lag,
                                               l.bits, l.errors, l.err_words, l.losses, l.searches})
    port = LiteDRAMNativePort("write", 24, 16)
    c = CaptureLane(port, 2048)
    out["capture lane (packer, 2048-word FIFO, converters, DMA)"] = (c, {c.rx, c.decim_sel, c.run, c.clear, c.clear_sys,
        c.base, c.src, c.alt_valid, c.alt_data, c.overflow, c.words_dp, c.dma_words, c.idle, port.cmd.valid,
        port.cmd.ready, port.cmd.addr, port.wdata.valid, port.wdata.ready, port.wdata.data})
    d = DDC()
    out["GNSS DDC (one lane)"] = (d, {d.rx, d.enable, d.dtheta, d.shift, d.valid, d.data})
    t = Timebase(sim=True)
    ios = {t.count, t.startctl.arm, t.startctl.cancel, t.startctl.mode, t.startctl.target, t.startctl.start,
           t.startctl.start_count} | {s.samples for s in t.samplers} | \
          {x for e in t.edges for x in (e.edge, e.edge_count, e.quarter, e.interval, e.n_edges, e.holdoff)}
    out["timebase (count, 2 PPS inputs, start control)"] = (t, ios)
    from cores.monitor import MonitorCore
    srcs = [Signal(40, name=f"s{i}") for i in range(5)]
    wr = [Signal(name="w0"), Signal(name="w1")]
    m = MonitorCore(srcs, wr, 5e9)
    out["in-flight monitor correlator (DDC with LUT-RAM windows, averager; with_correlator only)"] = (m, set(srcs) |
        set(wr) | {m.src, m.inv, m.lane, m.P, m.start, m.stop, m.misaligned, m.avg.periods, m.avg.shift,
                   m.ddc.dtheta, m.ddc.csum_i, m.ddc.csum_q, m.ddc.rom_we, m.ddc.rom_adr, m.ddc.rom_dat,
                   m.avg.rd_adr, m.avg.rd_i, m.avg.rd_q, m.avg.done, m.avg.running, m.avg.saturated, m.avg.seen})
    from cores.clkmon import ClockMeters
    pps = [Signal(name="p0"), Signal(name="p1")]
    fast = [Signal(name=f"f{i}") for i in range(4)]
    meters = [("clk25", "sys", None, 25e6), ("dp", "gray", "dp", 125e6), ("p2c", "pre", (fast[0], "pa"), 1),
              ("ref", "gray", "refmon", 1), ("rx0", "pre", (fast[1], "pb"), 1), ("rx1", "pre", (fast[2], "pc"), 1),
              ("mon", "pre", (fast[3], "pd"), 1), ("eth", "gray", "eth_rx", 1)]
    c = ClockMeters(meters, pps, 62.5e6)
    out["clock meters (8 meters, the select readout; no CSR bank)"] = (c, set(pps) | set(fast) |
        {x.status for x in c.get_csrs() if hasattr(x, "status")})
    return out


def convert_core(name, mod, ios):
    """Verilog in the core's own directory (migen writes memory .init files to the working directory: so this
    runs in the main thread, one core after another)."""
    from migen.fhdl.verilog import convert
    safe = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]
    d = os.path.join(OUT, safe)
    os.makedirs(d, exist_ok=True)
    cwd = os.getcwd()
    os.chdir(d)
    try:
        convert(mod, ios=ios, name="top").write(os.path.join(d, "top.v"))
    finally:
        os.chdir(cwd)
    return d


def synth(name, d):
    log = os.path.join(d, "yosys.log")
    subprocess.run(["yosys", "-q", "-l", log, "-p", "read_verilog top.v; synth_ecp5 -top top; stat"], cwd=d,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    s = open(log).read().split("Printing statistics")[-1]
    def n(cell):
        m = re.search(rf"\s(\d+)\s+(?:\S+\s+)?{cell}\b", s) or re.search(rf"{cell}\s+(\d+)", s)
        return int(m.group(1)) if m else 0
    lut = n("LUT4") + 2 * n("PFUMX") * 0 + n("CCU2C") * 2
    return name, {"LUT4": n("LUT4"), "CCU2C": n("CCU2C"), "TRELLIS_FF": n("TRELLIS_FF"), "DP16KD": n("DP16KD"),
                  "MULT18X18D": n("MULT18X18D"), "TRELLIS_DPR16X4": n("TRELLIS_DPR16X4"), "PFUMX": n("PFUMX"),
                  "L6MUX21": n("L6MUX21")}


def main():
    cs = cores()
    dirs = {name: convert_core(name, *v) for name, v in cs.items()}
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(lambda kv: synth(*kv), dirs.items()))
    lines = ["# Core sizes (generated by tools/core_sizes.py; Yosys synth_ecp5 of each core alone, before place "
             "and route)", "",
             "LUT4 equivalents = LUT4 + 2 x CCU2C (a carry cell holds two LUT4s). In the SoC, Yosys and nextpnr "
             "share and pack some of this, so the sum is an upper bound of the cores' share.", "",
             "| core | LUT4 | CCU2C | LUT4 equivalents | FF | DP16KD | MULT18X18D | DPR16X4 (LUTRAM) |",
             "|---|---|---|---|---|---|---|---|"]
    for name, r in res:
        lines.append(f"| {name} | {r['LUT4']} | {r['CCU2C']} | {r['LUT4'] + 2 * r['CCU2C']} | {r['TRELLIS_FF']} | "
                     f"{r['DP16KD']} | {r['MULT18X18D']} | {r['TRELLIS_DPR16X4']} |")
    lines += ["", "The pattern player's row is not its size in the SoC: alone, Yosys maps its 10,240 x 40-bit RAM to LUT "
              "RAM (DPR16X4); in the SoC it is block RAM, 25 DP16KD a lane (build/45F_5g/report.json: 94 DP16KD in "
              "all). Its logic is the barrel shift, the position arithmetic and the PRBS sources, a few hundred LUT4s."]
    open(os.path.join(GW, "docs", "CORE_SIZES.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
