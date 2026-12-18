#!/usr/bin/env python3
"""Compare a build's generated LPF with the board's dronechirp_ecp5.lpf, ball for ball (README section 15).

    python3 tools/lpf_compare.py [OURS.lpf [BOARD.lpf [PINS.json]]]
        defaults: build/45F_5g/gateware/dronechirp.lpf, dronechirp_ecp5.lpf, ../build/fpga_pins.json

1. The LOCATE COMP balls of each: those only in ours must be the DCU's dedicated balls (pinmap.SERDES: the board's
   LPF leaves them out); those only in the board's must be nets the gateware does not use (UNUSED below).
2. On every ball in both: the board's port must name the pin plan's net on that ball (its LPF names ports after the
   nets, lower case), and so must ours, by the resource names of dc_platform.py (RENAME below): a swap within a bus
   on either side shows here.
3. (2026-12-18) Each FREQUENCY PORT of the board's must be in ours, on the same net and at the same MHz: the build
   reads only ours (LiteX writes it from soc.py's add_period_constraint), so the board's clock rates reach nextpnr's
   timing check only if the two agree (REF_MON at 125 MHz, netlist rp18).
Exits 1 on anything else."""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, GW)
import pinmap

UNUSED = {"FTDI_DTR_N", "FTDI_RTS_N", "SPARE7_0", "SPARE7_1"}      # on the board, not used by the gateware
# LiteX port prefix -> the board's net prefix (lower case), for dc_platform.py's resource names
RENAME = [("pod_", ""), ("user_led", "led"), ("serial_", "uart_"), ("i2c_", "pmcu_"), ("eth_rx_data", "eth_rxd"),
          ("eth_tx_data", "eth_txd"), ("eth_clocks_tx", "eth_txc"), ("eth_clocks_rx", "eth_rxc"),
          ("spiflash4x_dq", "flash_io"), ("spiflash4x_", "flash_"), ("sdram_clock", "sdram_clk"),
          ("sdram_dm0", "sdram_dqml"), ("sdram_dm1", "sdram_dqmh"), ("tp0", "spare3_0"), ("tp1", "spare3_1"),
          ("refclk_fab", "p2c_clk_p"), ("ref_mon", "ref_mon_p"), ("sdcard_data", "sd_d"), ("sdcard_", "sd_"),
          ("emmc_data", "emmc_d"), ("f9p_i2c0_", "f9pa_"), ("f9p_i2c1_", "f9pb_"), ("f9p_i2c_", "f9pa_"),
          ("telem_serial_", "telem_"), ("imu_int0", "imu_int1"), ("imu_int1", "imu_int2")]


def norm(p):
    return re.sub(r"\[(\d+)\]", r"\1", p).lower()


def as_net(p):
    p = norm(p)
    for a, b in RENAME:
        if p.startswith(a):
            return b + p[len(a):]
    return p


def balls(fn):
    out = {}
    for name, site in re.findall(r'LOCATE COMP "([^"]+)" SITE "([^"]+)"', open(fn).read()):
        out.setdefault(site, []).append(name)
    return out


def freqs(fn):
    return {norm(p): float(f) for p, f in re.findall(r'FREQUENCY PORT "([^"]+)" ([0-9.]+) MHZ', open(fn).read(), re.I)}


def main():
    args = sys.argv[1:] + [None] * 3
    ours_fn = args[0] or os.path.join(GW, "build", "45F_5g", "gateware", "dronechirp.lpf")
    board_fn = args[1] or os.path.join(GW, "dronechirp_ecp5.lpf")
    pins_fn = args[2] or os.path.join(GW, "..", "build", "fpga_pins.json")
    ours, board = balls(ours_fn), balls(board_fn)
    net_of = {}
    for n, b in json.load(open(pins_fn))["assign"].items():
        net_of.setdefault(b, []).append(n)
    serdes = {b for pp in pinmap.SERDES.values() for b in pp.values()}
    bad = []
    print(f"ours:  {sum(map(len, ours.values()))} ports on {len(ours)} balls ({os.path.relpath(ours_fn, GW)})")
    print(f"board: {sum(map(len, board.values()))} ports on {len(board)} balls ({os.path.relpath(board_fn, GW)})")
    only_o, only_b = sorted(set(ours) - set(board)), sorted(set(board) - set(ours))
    print(f"only in ours ({len(only_o)}): " + ", ".join(f"{b} {'/'.join(ours[b])}" for b in only_o))
    print(f"only in the board's ({len(only_b)}): " + ", ".join(f"{b} {'/'.join(board[b])}" for b in only_b))
    bad += [f"{b}: {ours[b]} only in ours, not a SerDes ball" for b in only_o if b not in serdes]
    bad += [f"{b}: {board[b]} only in the board's, net {net_of.get(b)} not in UNUSED" for b in only_b
            if not set(net_of.get(b, [])) & UNUSED]
    common = sorted(set(ours) & set(board))
    for b in common:
        nets = [n.lower() for n in net_of.get(b, [])]
        bad += [f"{b}: the board's port {p}, the plan's net {net_of.get(b)}" for p in board[b] if norm(p) not in nets]
        bad += [f"{b}: our port {p} (net {as_net(p)}), the plan's net {net_of.get(b)}" for p in ours[b]
                if as_net(p) not in nets]
        if len(ours[b]) > 1:
            bad.append(f"{b}: used twice in ours: {ours[b]}")
    fo = {as_net(p): f for p, f in freqs(ours_fn).items()}
    fb = freqs(board_fn)
    if not fb:
        bad.append("no FREQUENCY PORT in the board's LPF: no clock rate compared")
    for p, f in sorted(fb.items()):
        if p not in fo:
            bad.append(f"FREQUENCY {p} {f:g} MHz: the board's, not constrained in ours")
        elif abs(fo[p] - f) > 1e-6:
            bad.append(f"FREQUENCY {p}: the board's {f:g} MHz, ours {fo[p]:g} MHz")
    print(f"clocks: {len(fb)} of the board's " + ", ".join(f"{p} {f:g}" for p, f in sorted(fb.items()))
          + f" MHz; {sum(p in fo and abs(fo[p] - f) <= 1e-6 for p, f in fb.items())} the same in ours")
    print(f"common balls: {len(common)}; mismatches: {len(bad)}")
    for x in bad:
        print("  " + x)
    print("PASS: ball for ball, apart from the expected differences" if not bad else "FAIL")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
