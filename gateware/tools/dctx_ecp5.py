#!/usr/bin/env python3
"""dctx_ecp5.py: run a DroneChirp-ECP5 board over Ethernet (UDP), with the commands of the Brain-1's dctx.py.

    dctx_ecp5.py [-H 192.168.10.50] info [--pod]      the board, the DCU, the lanes, TX_EN, PPS, the delay
    dctx_ecp5.py pod                                   the pod circuits' telemetry (the pMCU over I2C)
    dctx_ecp5.py pattern load FILE [-l 0|1|both] [--p0 N] [--save SLOT]
    dctx_ecp5.py pattern prbs [7|15|31] | zeros | status | slots | flash SLOT [--p0 N] | phase P0
    dctx_ecp5.py start [--at now|pps|f9p|count] [--count N]    both lanes, in the same cycle
    dctx_ecp5.py stop | reset
    dctx_ecp5.py txen on|off [--force] [--pod]
    dctx_ecp5.py band [A|B|both] [A|B|C|D]             the pod's filter rows
    dctx_ecp5.py loopback [-l 0|1] [-t SECONDS] [--clear] [--relock]
    dctx_ecp5.py pps [-n N] [--falling 0|1] [--clear]
    dctx_ecp5.py tx [-l 0|1] [--txpol 0|1] [--rxpol 0|1]
    dctx_ecp5.py delay [VALUE]                         the MC100EP196B word (about 10 ps a step; I2C, U107)
    dctx_ecp5.py eyescan [--start 480 --stop 543 --step 1] [--lanes both] [--apply] [--enable-tx] [--csv F]
    dctx_ecp5.py rxsel loopback|gnss [--gnss-en]
    dctx_ecp5.py capture start [--lanes both --decim 20 --words N --trigger now|pps|f9p|count]
    dctx_ecp5.py capture status | read -l 0 -o FILE [--bytes N]
    dctx_ecp5.py config [show | set KEY=VALUE ... | save]
    dctx_ecp5.py rd ADDR [N] | wr ADDR VALUE | dcu restart|rx|sci ... | reboot
    dctx_ecp5.py clocks [--pps gpsdo|f9p]               every clock: Hz against CLK25 and PPS, ppb, present
    dctx_ecp5.py trig SOURCE [--invert] [--level 0|1] [--width CYCLES]     TRIG OUT (level start pps eyescan
                                                       wrap0 wrap1 monitor pps_f9p)
    dctx_ecp5.py monitor --fc MHZ [--sweep START STOP STEP] [--periods M] [--source mon] [--ref tx0|none]
                         [--chan A|B] [--lane 0] [--csv F] [--plot F.png]   the in-flight monitor, line by line
    dctx_ecp5.py dcu1tx zeros|lane0|lane1 [--idle]      DCU1 ch0 TX, the test port
    dctx_ecp5.py pmcu-reset | alert-usb on|off [--save]  PMCU_NRST pulse; alerts on the USB heater limit
    dctx_ecp5.py alert [--clear]                       the pMCU's alerts (its ALERT_LATCH, polled at 10 Hz)
    dctx_ecp5.py memcheck [--repair]                   the patterns' and the DDC tables' RAMs against what they
                                                       should hold; --repair writes what is wrong again
    dctx_ecp5.py monsel A|B                            the monitor's RF switch (U107 P16)
    dctx_ecp5.py wdt [status|arm|disarm|stop] [--save]  WDT_KICK's kicker and the pMCU's WDT_EN (CONTROL[13]); --save
                                                       stores CAL_WDT_ARM (armed at every power-up); stop: no more
                                                       kicks (the FPGA reloads 10-30 s later if armed)
    dctx_ecp5.py flash [status|protect]                 the flash map and the golden region's block protection
    dctx_ecp5.py pmcu-image [status | load FILE [--save] | pack FILE -o OUT]   stage a pMCU image (.bin from
                                                       0x08000000), store it, or pack it for a flash region (JTAG)
    dctx_ecp5.py pmcu-flash [FILE] [--source staged|flash|golden] [--save] [--no-verify] [--stay] [--force]
                                                       reflash the pMCU through its ROM bootloader (recover.c)
    dctx_ecp5.py pmcu-boot probe | enter [--method auto|key|pin] | exit [--method reset|go] | read ADDR [N] |
                           erase FIRST COUNT              the ROM bootloader, a step at a time

The protocol is tools/proto.py (the firmware's firmware/proto.h is generated from it).  Patterns are ASCII 0/1
files, first bit on the wire first (tools/patlib.py).  Board IP and port: -H/-P, or DCTX_HOST/DCTX_PORT.
"""
import argparse, binascii, ipaddress, os, socket, struct, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import proto
import patlib

DEFAULT_HOST = os.environ.get("DCTX_HOST", "192.168.10.50")   # P24: the fixed fallback (or the DHCP address)
DEFAULT_PORT = int(os.environ.get("DCTX_PORT", str(proto.PORT)))
LANES = {"0": [0], "1": [1], "both": [0, 1], "A": [0], "B": [1]}


class DeviceError(Exception):
    pass


class Device(object):
    """Requests with retries.  A retry repeats the seq, and the firmware answers a repeated seq from its reply
    cache without acting again, so a lost reply never doubles a write."""
    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, timeout=0.5, retries=4):
        self.addr = (host, port)
        self.timeout, self.retries = timeout, retries
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
        self.seq = int(time.time() * 1000) & 0x7fffffff

    def _next(self):
        self.seq = (self.seq + 1) & 0xffffffff
        return self.seq

    def call(self, name, timeout=None, check=True, **kw):
        seq = self._next()
        pkt = proto.pack(name, seq, **kw)
        code = proto.COMMANDS[name][0] | 0x80
        for attempt in range(self.retries + 1):
            self.sock.sendto(pkt, self.addr)
            deadline = time.time() + (timeout or self.timeout)
            while time.time() < deadline:
                self.sock.settimeout(max(0.001, deadline - time.time()))
                try:
                    data, _ = self.sock.recvfrom(2048)
                except socket.timeout:
                    break
                if len(data) >= 12 and data[0] == proto.MAGIC and data[2] == code and \
                        struct.unpack_from("<I", data, 4)[0] == seq:
                    r = proto.unpack_reply(name, data)
                    if check and r["status"] != 0:
                        raise DeviceError(f"{name}: {r['status_name']}")
                    return r
        raise DeviceError(f"{name}: no reply from {self.addr[0]}:{self.addr[1]}")

    # -- the board ------------------------------------------------------------------------------------------
    def info(self):
        r = self.call("INFO")
        r["ident"] = r["ident"].decode(errors="replace")
        return r

    def status(self):
        return self.call("STATUS")

    def load_pattern(self, lane, bits, p0=0, save_slot=None, chunk=1024):
        data = patlib.pack_bytes(bits)
        self.call("PAT_BEGIN", lane=lane, save=1 if save_slot is not None else 0,
                  slot=save_slot if save_slot is not None else proto.NO_SLOT, nbits=len(bits), p0=p0)
        for off in range(0, len(data), chunk):
            self.call("PAT_DATA", lane=lane, offset=off, data=data[off:off + chunk])
        return self.call("PAT_COMMIT", lane=lane, crc32=binascii.crc32(data) & 0xffffffff,
                         timeout=5.0 if save_slot is not None else 2.0)

    def lane(self, lane, source="prbs", prbs=31, txpol=0, rxpol=0, fixed=0):
        return self.call("LANE", lane=lane, source=proto.SOURCES[source], prbs=proto.PRBS.get(prbs, 3),
                         txpol=txpol, rxpol=rxpol, fixed=fixed)

    def start(self, mode="now", target=0):
        return self.call("START", mode=proto.START_MODES[mode], target=target)

    def pod_read(self, sub, n):
        return self.call("POD_READ", sub=sub, n=n)["data"]

    def pod_snapshot(self):
        return bytearray(self.pod_read(0x4000, 0x80))

    def eyescan(self, start, stop, step=1, lanes=3, apply=False, enable_tx=False, settle_us=2000, dwell_us=5000,
                prbs=31):
        r = self.call("EYESCAN", start=start, stop=stop, step=step, lanes=lanes,
                      apply=(1 if apply else 0) | (2 if enable_tx else 0), settle_us=settle_us, dwell_us=dwell_us,
                      prbs=prbs, timeout=60.0, )
        sz = struct.calcsize(proto.EYESCAN_STEP)
        steps = []
        for i in range(r["n"]):
            v, lk, inv, e0, e1, l0, l1, bits = struct.unpack_from(proto.EYESCAN_STEP, r["steps"], i * sz)
            steps.append(dict(value=v, locked=lk, inverted=inv, err=[e0, e1], lag=[l0, l1], bits=bits))
        r["steps"] = steps
        return r

    def capture_read(self, lane, nbytes, chunk=1 << 20):
        """The capture buffer of `lane` (nbytes), asking again for any 1024-byte packet that did not arrive."""
        out = bytearray(nbytes)
        have = set()
        want = [(o, min(chunk, nbytes - o)) for o in range(0, nbytes, chunk)]
        for attempt in range(6):
            missing = []
            for off, ln in want:
                seq = self._next()
                self.sock.sendto(proto.pack("CAP_READ", seq, lane=lane, offset=off, length=ln), self.addr)
                expect = set(range(off, off + ln, 1024))
                deadline = time.time() + 2.0 + ln / 20e6
                while expect and time.time() < deadline:
                    self.sock.settimeout(max(0.001, deadline - time.time()))
                    try:
                        data, _ = self.sock.recvfrom(2048)
                    except socket.timeout:
                        break
                    if len(data) < 20 or data[2] != (proto.COMMANDS["CAP_READ"][0] | 0x80):
                        continue
                    r = proto.unpack_reply("CAP_READ", data)
                    if r["status"]:
                        raise DeviceError("CAP_READ: " + r["status_name"])
                    o = r["offset"]
                    out[o:o + len(r["data"])] = r["data"]
                    expect.discard(o)
                    have.add(o)
                    if r["last"] and not expect:
                        break
                missing += [(o, min(1024, off + ln - o)) for o in sorted(expect)]
            if not missing:
                return bytes(out)
            want = missing
        raise DeviceError(f"capture read: {len(want)} packets never arrived")


# -- formatting -----------------------------------------------------------------------------------------------
def ip_str(v):
    return str(ipaddress.IPv4Address(v))


def mac_str(b):
    return ":".join(f"{x:02x}" for x in b)


DCU_TX = ["reset", "wait TX PLL", "release TX PCS", "sync", "ready", "opening the memories", "shutting the memories", "?"]


def fmt_status(s):
    st = s["dcu_status"]
    lag_state = ["idle", "search", "LOCKED", "?"]
    out = [f"DCU           : TX {'ready' if st & 1 else 'NOT ready'} ({DCU_TX[(st >> 16) & 7]}), "
           f"RX ready {st >> 1 & 3:02b}, TX PLL {'LOL' if st >> 4 & 1 else 'locked'}, RX LOL {st >> 5 & 3:02b}, "
           f"LOS {st >> 7 & 3:02b}, FIFO errors RX {st >> 9 & 3:02b} TX {st >> 11 & 3:02b}; {st >> 19 & 0x1fff} Mb/s, "
           f"{s['dcu_resets'] & 0xffff} TX inits; its memories {'open' if st >> 13 & 1 else 'SHUT'}"
           f"{', READ ON A BAD CLOCK: run memcheck --repair' if st >> 14 & 1 else ''}",
           fmt_clock_line(s),
           f"TX_EN         : request {s['pod_control'] & 1}, pin {s['pod_status'] & 1}; RX_SEL {s['pod_control'] >> 2 & 1} "
           f"({'GNSS' if s['pod_control'] >> 2 & 1 else 'loopback'}), GNSS_EN {s['pod_control'] >> 3 & 1}; "
           f"alert {'ACTIVE' if not s['pod_status'] >> 1 & 1 else 'none'} (seen {s['pod_status'] >> 2 & 1}, "
           f"{s['pod_status'] >> 16} begun{'' if s['pod_status'] >> 4 & 1 else '; the pMCU did not answer the poll'})",
           f"delay         : {fmt_applied(s['delay_applied'])} (word {s['delay_value']}{', busy' if s['delay_busy'] else ''})",
           f"count         : {s['count']} (40-bit words since the DCU came up); starts {s['n_starts']}, "
           f"last at {s['start_count']}{', ARMED' if s['start_state'] & 1 else ''}"]
    for ln in range(2):
        pos, lag = s[f"lane{ln}_pos"], s[f"lane{ln}_lag"]
        src = ["pattern", "PRBS", "fixed", "zeros"][s[f"lane{ln}_source"] & 3]
        n = 40 * s[f"lane{ln}_k"] + s[f"lane{ln}_r"]
        out.append(f"lane {ln}        : {src}, N = {n} bits, p0 {s[f'lane{ln}_p0']}; "
                   f"{'running at ' + str(pos & 0xfffff) if pos >> 20 & 1 else 'stopped'}; loopback "
                   f"{lag_state[lag >> 16 & 3]}{' inverted' if lag >> 18 & 1 else ''} lag {lag & 0xffff}, "
                   f"{s[f'lane{ln}_errors']} errors in {s[f'lane{ln}_bits']} bits")
    cs = s["cap_status"]
    out.append(f"capture       : {'armed ' if cs & 1 else ''}{'running ' if cs & 2 else ''}{'done ' if cs & 4 else ''}"
               f"overflow {cs >> 4 & 3:02b}, start count {s['cap_start_count']}, DMA {s['cap_dma0']}/{s['cap_dma1']}")
    ms = s["mon_status"]
    out.append(f"monitor       : {fmt_mon_state(ms)}; DCU1 RX {'ready' if s['dcu1_status'] >> 1 & 1 else 'not ready'}")
    bl = s["board_levels"]
    out.append(f"board inputs  : BUCK5_PG {bl & 1 if bl >> 9 & 1 else 'n/a'} ({'the drone 5 V buck up' if bl & 1 else 'no buck: USB power'}); "
               f"IMU INT1 {s['imu0_count']} edges (last at count {s['imu0_stamp']}), INT2 {s['imu1_count']} edges")
    out += fmt_power(s)
    return out


def fmt_power(s):
    """The pMCU's power block (docs/INTERFACES.md 3.1, 0x4100), as cached by the firmware."""
    if s["power_age_ms"] == 0xffffffff:
        return ["power (pMCU) : not read yet (no pMCU answer)"]
    cc = ["none", "default USB", "1.5 A", "3.0 A"][s["usb_cc"] & 3]
    rails = ", ".join(f"{r} {s[r + '_mv'] / 1000:.3f} V {s[r + '_ma']} mA" for r in proto.POWER_RAILS)
    return [f"power (pMCU) : {proto.POWER_SOURCES.get(s['power_source'], s['power_source'])}; USB-C {cc}"
            f"{' (CC2)' if s['usb_cc'] >> 2 & 1 else ''}, CC {s['cc1_mv']}/{s['cc2_mv']} mV; heaters capped at "
            f"{s['heater_cap_mw']} mW (source allows {s['source_cap_mw']}){'; LIMITED BY USB' if s['pmcu_status'] >> 13 & 1 else ''}; "
            f"RAIL_BAD {s['rail_bad']:#06x}, FAULTS2 {s['faults2']:#06x}; {s['power_age_ms']} ms old",
            f"rails        : {rails}"]


def fmt_mon_state(ms):
    return (("running " if ms & 1 else "") + ("done " if ms & 2 else "") + ("MISALIGNED " if ms & 4 else "") +
            ("SATURATED " if ms & 8 else "") + f"periods seen {ms >> 16}")


def fmt_clock_line(s):
    """STATUS's clock fields: one compact line (the `clocks` command has the full table)."""
    pres = s["clk_present"]
    parts = []
    for i, c in enumerate(proto.CLOCK_NAMES):
        if not pres >> (8 + i) & 1:
            continue
        hz = s[f"{c}_hz"]
        parts.append(f"{c} {hz / 1e6:.4f}" + ("" if pres >> i & 1 else " ABSENT"))
    pps = pres >> 16 & 3
    return (f"clocks (MHz)  : {', '.join(parts)}; PPS GPSDO {'yes' if pps & 1 else 'NO'}, F9P {'yes' if pps & 2 else 'NO'}; "
            f"REF_MON {s['ref_mon_ppb']:+d} ppb, CLK25 {s['clk25_ppb']:+d} ppb against PPS")


# -- the clocks, TRIG OUT and the monitor ------------------------------------------------------------------
def clocks(d, pps_sel=None):
    r = d.call("CLOCKS", action=0 if pps_sel is None else 1, pps_sel=pps_sel or 0)
    n = struct.calcsize(proto.CLOCK_ROW)
    rows = {}
    for i, c in enumerate(proto.CLOCK_NAMES):
        rows[c] = dict(zip(proto.CLOCK_ROW_FIELDS, struct.unpack_from(proto.CLOCK_ROW, r["rows"], i * n)))
    r["clocks"] = rows
    return r


def cmd_clocks(d, a):
    r = clocks(d, None if a.pps is None else {"gpsdo": 0, "f9p": 1}[a.pps])
    print(f"PPS: GPSDO {'present' if r['pps_present'] & 1 else 'ABSENT'}, F9P {'present' if r['pps_present'] & 2 else 'ABSENT'};"
          f" gating PPS {['GPSDO', 'F9P'][r['pps_sel']]}; CLK25 x 5/2 between edges: {r['pps_sys0']} / {r['pps_sys1']}")
    print(f"{'clock':8s} {'present':7s} {'Hz (CLK25)':>14s} {'Hz (PPS)':>14s} {'ppb (PPS)':>10s} {'nominal':>12s}")
    for c, row in r["clocks"].items():
        if not row["built"]:
            print(f"{c:8s} (not in this build)")
            continue
        print(f"{c:8s} {'yes' if row['present'] else 'NO':7s} {row['hz']:14d} {row['hz_pps']:14d} "
              f"{row['ppb_pps']:+10d} {row['nominal_hz']:12d}")
    return r


def cmd_trig(d, a):
    r = d.call("TRIG", source=proto.TRIG_SOURCES[a.source], invert=int(a.invert), level=a.level, width=a.width)
    print(f"TRIG OUT: {a.source}{' inverted' if a.invert else ''}, width {a.width} x 8 ns"
          f"{'' if r['built'] else ' (no TRIG_OUT pin in this build)'}; control {r['control']:#010x}")
    return r


def monitor_run(d, fc, periods=64, source="mon", lane=0, chan=0, shift=12, invert=0, timeout=10.0):
    """One monitor run: returns dict(fc, N, M, acc_i, acc_q, state) (f_c snapped to the coherent grid)."""
    import monlib
    st, info = d.status(), d.info()
    fs = info["linerate_mbps"] * 1e6
    N = 40 * st[f"lane{lane}_k"] + st[f"lane{lane}_r"]
    if N % 400:
        raise DeviceError(f"lane {lane}'s pattern is {N} bits: the monitor needs a multiple of 400")
    fcs, dth, grid = monlib.snap(fs, N, fc)
    ci, cq = monlib.coefficients(fs, fcs)
    r = d.call("MON_START", source=proto.MON_SOURCES[source], invert=invert, lane=lane, shift=shift, mon_sel=chan,
               period_words=N // 40, periods=periods, dtheta=dth, coeffs=struct.pack("<160b", *ci, *cq))
    L = r["samples"]
    t0 = time.time()
    while True:
        ms = d.call("MON_STATUS")
        if ms["state"] & 2:
            break
        if time.time() - t0 > timeout:
            raise DeviceError(f"monitor not done after {timeout} s: {fmt_mon_state(ms['state'])}")
        time.sleep(0.01)
    acc = []
    for off in range(0, L, 80):
        k = min(80, L - off)
        rr = d.call("MON_READ", offset=off, count=k)
        acc += struct.unpack(f"<{2 * k}q", rr["data"][:16 * k])
    return dict(fc=fcs, grid=grid, fs=fs, N=N, M=periods, acc_i=acc[0::2], acc_q=acc[1::2], state=ms["state"],
                samples=L)


def monitor_lines(run):
    import monlib
    return monlib.lines(run["acc_i"], run["acc_q"], run["M"], run["fs"], run["N"], run["fc"])


def cmd_monitor(d, a):
    import numpy as np
    centres = [a.fc] if not a.sweep else list(np.arange(a.sweep[0], a.sweep[1] + a.sweep[2] / 2, a.sweep[2]))
    rows = []
    for fc in centres:
        run = monitor_run(d, fc * 1e6, a.periods, a.source, a.lane, {"A": 0, "B": 1}[a.chan.upper()], a.shift)
        f, X, m = monitor_lines(run)
        keep = np.abs(m) <= (run["samples"] * 0.4 if len(centres) > 1 else run["samples"])   # the flat part
        R = None
        if a.ref != "none":
            ref = monitor_run(d, fc * 1e6, a.periods, a.ref, a.lane, 0, a.shift)
            _, Xr, _ = monitor_lines(ref)
            with np.errstate(divide="ignore", invalid="ignore"):
                R = X / Xr
        if run["state"] & 12:
            print(f"warning: f_c {run['fc'] / 1e6:.4f} MHz: {fmt_mon_state(run['state'])}")
        for i in np.nonzero(keep)[0]:
            rows.append((f[i], X[i], None if R is None else R[i], None if R is None else Xr[i]))
    rows.sort(key=lambda r: r[0])
    if a.csv:
        with open(a.csv, "w") as fo:
            fo.write("f_hz,re,im,db,deg" + (",ratio_db,ratio_deg,ref_db" if a.ref != "none" else "") + "\n")
            for fr, x, rr, xr in rows:
                line = f"{fr:.1f},{x.real:.6g},{x.imag:.6g},{20 * np.log10(abs(x) + 1e-30):.3f},{np.degrees(np.angle(x)):.3f}"
                if rr is not None:
                    line += f",{20 * np.log10(abs(rr) + 1e-30):.3f},{np.degrees(np.angle(rr)):.3f},{20 * np.log10(abs(xr) + 1e-30):.3f}"
                fo.write(line + "\n")
        print(f"wrote {len(rows)} lines to {a.csv}")
    strong = sorted(rows, key=lambda r: -abs(r[3] if r[3] is not None else r[1]))[:a.top]
    print(f"{'f (MHz)':>12s} {'line (dB)':>10s} {'phase':>8s}" + ("  ratio (dB, deg)" if a.ref != "none" else ""))
    for fr, x, rr, xr in sorted(strong, key=lambda r: r[0]):
        print(f"{fr / 1e6:12.4f} {20 * np.log10(abs(x) + 1e-30):10.2f} {np.degrees(np.angle(x)):8.2f}" +
              (f"  {20 * np.log10(abs(rr) + 1e-30):7.2f} {np.degrees(np.angle(rr)):8.2f}" if rr is not None else ""))
    if a.plot:
        try:
            plot_lines(rows, a.plot, a.ref != "none")
            print(f"wrote {a.plot}")
        except ImportError:
            print("no plot: matplotlib is not installed for this Python (the CSV has every line)")
    return rows


def plot_lines(rows, fn, with_ratio):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f = np.array([r[0] for r in rows]) / 1e6
    X = np.array([r[1] for r in rows])
    n = 3 if with_ratio else 2
    fig, ax = plt.subplots(n, 1, figsize=(10, 2.6 * n), sharex=True)
    ax[0].plot(f, 20 * np.log10(np.abs(X) + 1e-30), ".", ms=3)
    ax[0].set_ylabel("line (dB)")
    ax[0].set_title("In-flight monitor: the received lines")
    if with_ratio:
        R = np.array([r[2] for r in rows])
        Xr = np.array([r[3] for r in rows])
        ok = np.abs(Xr) > 0.1 * np.abs(Xr).max()
        ax[1].plot(f[ok], 20 * np.log10(np.abs(R[ok])), ".", ms=3)
        ax[1].set_ylabel("monitor / TX (dB)")
        ax[2].plot(f[ok], np.degrees(np.unwrap(np.angle(R[ok]))), ".", ms=3)
        ax[2].set_ylabel("phase (deg, unwrapped)")
    else:
        ax[1].plot(f, np.degrees(np.angle(X)), ".", ms=3)
        ax[1].set_ylabel("phase (deg)")
    ax[-1].set_xlabel("f (MHz)")
    for x in ax:
        x.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(fn, dpi=110)
    plt.close(fig)


def cmd_pmcu_reset(d, a):
    r = d.call("PMCU_RESET", timeout=8.0)
    print(f"pMCU reset: its PLL relocked after {r['relock_ms']} ms; the delay chip is driven again")


def cmd_alert_usb(d, a):
    r = d.call("ALERT_USB", on=int(a.state == "on"), save=int(a.save), timeout=3.0)
    print(f"alerts on a USB heater limit: {a.state}{' (saved)' if a.save else ''}; pMCU CONTROL {r['control']:#06x}")


# the pMCU's STATUS bits, which ALERT_LATCH's follow (docs/INTERFACES.md 3.1)
PMCU_STATUS_BITS = ["lock lost", "ref present", "SENS_ALARM", "REFCLK on", "outputs on", "zone excursion", "rail bad",
                    "over-temperature", "TX_EN", "warm-up", "sensor fault", "heater fault", "THERM_N", "USB limit",
                    "telemetry chip fault", "+2V8_GNSS bad"]


def cmd_alert(d, a):
    r = d.call("ALERT", clear=int(a.clear))
    names = lambda v: ", ".join(n for i, n in enumerate(PMCU_STATUS_BITS) if v >> i & 1) or "none"
    print(f"alert: {'ACTIVE' if r['flags'] & 1 else 'none'} at the last poll ({r['age_ms']} ms ago"
          f"{'' if r['flags'] & 4 else ', NOT ANSWERED'}); {r['count']} begun; seen since the last clear: "
          f"{'yes' if r['flags'] & 2 else 'no'}")
    print(f"  collected: 0x{r['bits']:04x} ({names(r['bits'])}); last latch 0x{r['latch']:04x}; "
          f"pMCU STATUS 0x{r['pmcu_status']:04x}{'; cleared' if a.clear else ''}")


def cmd_memcheck(d, a):
    """The block RAMs read on the DCU's clock against what they should hold (README section 20)."""
    r = d.call("MEMCHECK", repair=int(a.repair), timeout=10.0)
    fl = r["flags"]
    def line(what, present, bad, more=""):
        print(f"  {what}: " + ("not compared" if not present else "right" if not bad else f"{bad} WRONG{more}"))
    print(f"memories on the DCU's clock: {'open' if fl & 8 else 'SHUT'}"
          f"{'; the TX PLL lost lock while they were being read' if fl & 16 else ''}")
    line("the DDC's NCO tables", fl & 1, r["table_bad"], f", the first at {r['first']}")
    for ln in range(2):
        line(f"lane {ln}'s pattern", fl >> (1 + ln) & 1, r[f"pat{ln}_bad"])
    if a.repair:
        print("  after the repair: " + ("all right" if not r["left"] else f"{r['left']} STILL WRONG"))
    if r["left"]:
        sys.exit(1)


# -- the first-bitstream safety items (docs/RECOVERY.md) ------------------------------------------------------------
def fmt_kicker(k):
    return (f"kicker {k:#010x}: WDT_KICK {'toggling' if k & 2 else 'STILL'}"
            f"{', in the boot grace' if k & 6 == 6 else ', grace ran out with no kick' if k & 6 == 4 else ''}"
            f"{', STOPPED' if k & 8 else ''}{', free-running' if k & 16 else ''}; {k >> 16} leases, {k >> 8 & 255} bad writes")


def cmd_wdt(d, a):
    r = d.call("WDT", action=proto.WDT_ACTIONS[a.action], save=int(a.save), timeout=3.0)
    print(fmt_kicker(r["kicker"]))
    if not r["answered"]:
        print("pMCU: no answer (blank, in reset or in its bootloader: WDT_EN floats low, the watchdog is off)")
        return
    c, bo, ca = r["pmcu_control"], r["boot_opt"], r["cal_wdt_arm"]
    print(f"pMCU: CONTROL[13] {'ARMED' if c & 0x2000 else 'disarmed'} (CONTROL {c:#06x}); WDT_EN driven "
          f"{'high' if bo & 0x2000 else 'low'} (BOOT_OPT {bo:#06x}); stored CAL_WDT_ARM {ca:#06x} "
          f"({'armed at power-up' if ca == 1 else 'off at power-up'})")
    if a.action == "stop":
        print("kicks stopped: with the watchdog armed the FPGA reloads in 10-30 s (from the address its image names)")


def cmd_flash(d, a):
    r = d.call("FLASH", action=1 if a.action == "protect" else 0, timeout=3.0)
    m = [("bitstream", r["bitstream"]), ("firmware", r["firmware"]), ("pmcu image", r["pmcu"]),
         ("config", r["config"]), ("patterns", r["patterns"]), ("golden bitstream", r["golden"]),
         ("golden firmware", r["golden_firmware"]), ("golden pMCU image", r["golden_pmcu"]), ("jump block", r["jump"])]
    print("flash map: " + ", ".join(f"{n} {v:#08x}" for n, v in m) + f"; {r['slots']} pattern slots")
    probs = [t for b, t in proto.FLASH_PROBLEMS.items() if r["problems"] >> b & 1]
    print(f"golden region {r['golden']:#08x}-0xffffff: {proto.FLASH_PROT_STATES.get(r['prot_state'], '?')}"
          f" (at boot: {proto.FLASH_PROT_STATES.get(r['boot_state'], '?')}); SR1 {r['sr1']:#04x} SR2 {r['sr2']:#04x} "
          f"SR3 {r['sr3']:#04x}; {r['sr_writes']} status-register writes since power-up"
          + (f"; PROBLEMS: {', '.join(probs)}" if probs else ""))


def pmcu_stage(d, data, save=False):
    if len(data) > proto.PMCU_IMAGE_MAX:
        raise DeviceError(f"image of {len(data)} bytes: the pMCU takes {proto.PMCU_IMAGE_MAX} at most "
                          "(its last 2 kB page is the CAL block)")
    d.call("PMCU_IMAGE", action=1, size=len(data))
    for off in range(0, len(data), 1024):
        d.call("PMCU_IMAGE", action=2, offset=off, data=data[off:off + 1024])
    return d.call("PMCU_IMAGE", action=3, save=int(save), crc32=binascii.crc32(data) & 0xffffffff,
                  timeout=10.0 if save else 2.0)


def fmt_images(r):
    f = lambda n, c: f"{n} bytes, CRC {c:#010x}" if n else "none"
    return (f"pMCU images: staged {f(r['staged_size'], r['staged_crc'])}; flash {f(r['flash_size'], r['flash_crc'])}; "
            f"golden {f(r['golden_size'], r['golden_crc'])}")


PMCU_IMG_MAGIC, PMCU_IMG_HDR = 0x4D504344, 0x100     # firmware/recover.h: "DCPM", the header's room


def pmcu_region_blob(data):
    """A pMCU image as a flash region holds it (recover.h): magic, size, CRC-32, 0, padded to 256 bytes, the image."""
    if not 8 <= len(data) <= proto.PMCU_IMAGE_MAX:
        raise DeviceError(f"image of {len(data)} bytes: 8 to {proto.PMCU_IMAGE_MAX}")
    hdr = struct.pack("<IIII", PMCU_IMG_MAGIC, len(data), binascii.crc32(data) & 0xffffffff, 0)
    return hdr + b"\xff" * (PMCU_IMG_HDR - len(hdr)) + data


def cmd_pmcu_image(d, a):
    if a.action == "pack":                              # no board: a file for openFPGALoader (docs/RECOVERY.md 4)
        with open(a.file, "rb") as f:
            blob = pmcu_region_blob(f.read())
        with open(a.out, "wb") as f:
            f.write(blob)
        print(f"{a.out}: {len(blob)} bytes, for the flash's golden_pmcu (0xFC0000) or pmcu (0x2C0000) region")
        return
    if a.action == "load":
        with open(a.file, "rb") as f:
            r = pmcu_stage(d, f.read(), a.save)
    else:
        r = d.call("PMCU_IMAGE", action=0)
    print(fmt_images(r))


def fmt_recover(r):
    st = r["state"]
    who = ", ".join(n for b, n in ((1, "the ROM bootloader (0x51)"), (2, "the pMCU's firmware")) if st & b) or "nobody"
    out = f"answering: {who}"
    if st & 1:
        out += f"; bootloader protocol {r['bl_version'] >> 4}.{r['bl_version'] & 15}, {r['ncmds']} commands, PID {r['pid']:#05x}"
    if st & 2:
        out += f"; firmware {r['app_version'] >> 8}.{r['app_version'] & 255}"
    if st & 4:
        bo = r["boot_opt"]
        out += f"; BOOT_OPT {bo:#06x} (nBOOT_SEL {bo & 1}, state {bo >> 4 & 15}{' WAITING' if bo >> 4 & 15 == 1 else ''})"
    return out


def cmd_pmcu_boot(d, a):
    act = a.action
    if act == "probe":
        r = d.call("RECOVER", action=0, timeout=5.0)
    elif act == "enter":
        r = d.call("RECOVER", action=1, method=proto.RECOVER_ENTER[a.method or "auto"], timeout=8.0)
        print(f"entered: {proto.RECOVER_METHODS[r['method']]}")
    elif act == "exit":
        r = d.call("RECOVER", action=2, method=proto.RECOVER_EXIT[a.method or "reset"], timeout=10.0)
        print(f"left: {proto.RECOVER_METHODS[r['method']]}")
    elif act == "read":
        addr, n = int(a.args[0], 0), int(a.args[1], 0) if len(a.args) > 1 else 16
        r = d.call("RECOVER", action=3, addr=addr, n=n, timeout=3.0)
        for o in range(0, len(r["data"]), 16):
            print(f"  {addr + o:08x}: " + " ".join(f"{b:02x}" for b in r["data"][o:o + 16]))
        return
    elif act == "erase":
        first, count = int(a.args[0], 0), int(a.args[1], 0)
        r = d.call("RECOVER", action=5, addr=first, n=count, timeout=10.0)
        print(f"erased pages {first}-{first + count - 1}")
    print(fmt_recover(r))


def cmd_pmcu_flash(d, a):
    src = a.source
    if a.file:
        with open(a.file, "rb") as f:
            r = pmcu_stage(d, f.read(), a.save)
        print(fmt_images(r))
        src = src or "staged"
    flags = (1 if a.no_verify else 0) | (2 if a.stay else 0) | (4 if a.force else 0)
    r = d.call("RECOVER", action=6, source=proto.RECOVER_SOURCES[src or "staged"], flags=flags, timeout=120.0)
    m = r["method"]
    back = "not read back" if a.no_verify else f"read back, {r['errors']} differences"
    print(f"pMCU flashed from the {src or 'staged'} image: {r['pages']} pages erased, {r['bytes']} bytes written, {back}")
    print(f"  in: {proto.RECOVER_METHODS.get(m & 15, '?')}" +
          ("; still in the bootloader (--stay)" if a.stay else f"; out: {proto.RECOVER_METHODS.get(m >> 4, '?')}"))
    print("  " + fmt_recover(r))


def cmd_monsel(d, a):
    r = d.call("MON_SEL", sel={"A": 0, "B": 1}[a.chan.upper()])
    ap = {0: "A", 1: "B", 0xFF: "unreadable (U107 did not answer)"}.get(r["applied"], "?")
    print(f"monitor switch: channel {'AB'[r['sel']]} asked; U107 P16 reads channel {ap}")


def cmd_dcu1tx(d, a):
    r = d.call("DCU1_TX", source={"zeros": 0, "lane0": 1, "lane1": 2}[a.source], idle=int(a.idle))
    print(f"DCU1 ch0 TX: {a.source}{' (electrical idle)' if a.idle else ''}; DCU1 status {r['dcu1_status']:#x}")


# -- the commands -------------------------------------------------------------------------------------------
def cmd_info(d, a):
    i = d.info()
    print(f"board         : {i['ident']}  (firmware {i['fw_version'] >> 8}.{i['fw_version'] & 0xff}, "
          f"protocol {i['proto_version']}, up {i['uptime_s']} s)")
    print(f"line rate     : {i['linerate_mbps']} Mb/s from {i['refclk_khz'] / 1e3:g} MHz; pattern RAM "
          f"{i['pattern_depth']} words a lane ({patlib.capacity_bits(i['pattern_depth'])} bits); "
          f"{'LFE5UM5G-25F' if i['device_25f'] else 'LFE5UM5G-45F'}")
    print(f"network       : {ip_str(i['ip'])}:{i['udp_port']} ({mac_str(i['mac'])}), Etherbone {ip_str(i['eb_ip'])} "
          f"({mac_str(i['eb_mac'])}); pMCU at 0x{i['pmcu_addr']:02x}")
    for l in fmt_status(d.status()):
        print(l)
    if a.pod:
        cmd_pod(d, a)


def cmd_pod(d, a):
    import podi2c
    for l in podi2c.format_telemetry(podi2c.decode(d.pod_snapshot())):
        print(l)


def lanes_of(a):
    return LANES[str(a.lane)] if getattr(a, "lane", None) is not None else [0, 1]


def cmd_pattern(d, a):
    if a.action == "load":
        bits = patlib.read_pattern(a.arg)
        for ln in lanes_of(a):
            r = d.load_pattern(ln, bits, a.p0, a.save)
            print(f"lane {ln}: {len(bits)} bits from {a.arg}: k {r['k']}, r {r['r']}, {r['words']} RAM words, "
                  f"read back {'OK' if not r['verify_errors'] else str(r['verify_errors']) + ' WRONG'}, p0 {a.p0}"
                  + (f", saved to slot {a.save}" if a.save is not None else ""))
        notes = pattern_notes(bits)
        for n in notes:
            print("note: " + n)
    elif a.action == "prbs":
        for ln in lanes_of(a):
            d.lane(ln, "prbs", int(a.arg or 31))
        print(f"PRBS-{a.arg or 31} on lane(s) {lanes_of(a)}")
    elif a.action == "zeros":
        for ln in lanes_of(a):
            d.lane(ln, "zeros")
    elif a.action == "flash":
        for ln in lanes_of(a):
            r = d.call("PAT_FLASH", lane=ln, slot=int(a.arg), p0=a.p0, timeout=3.0)
            print(f"lane {ln}: slot {a.arg}: {r['nbits']} bits, {r['words']} words, read back "
                  f"{'OK' if not r['verify_errors'] else 'WRONG'}")
    elif a.action == "slots":
        r = d.call("PAT_SLOTS", timeout=3.0)
        for i in range(0, len(r["slots"]), 12):
            s, _, n, c = struct.unpack_from("<HHII", r["slots"], i)
            print(f"slot {s:3d}: {n:7d} bits, CRC32 {c:08x}")
    elif a.action == "phase":
        for ln in lanes_of(a):
            d.call("PHASE", lane=ln, p0=int(a.arg))
    elif a.action == "status":
        s = d.status()
        for l in fmt_status(s)[-3:-1]:
            print(l)


def pattern_notes(bits):
    """What the loopback checker and the CDR will make of a pattern (cf. DroneChirp-TXR dctx_pattern.py)."""
    notes = []
    run = best = 1
    for i in range(1, len(bits)):
        run = run + 1 if bits[i] == bits[i - 1] else 1
        best = max(best, run)
    ones = sum(bits) / len(bits)
    if best > 31:
        notes.append(f"longest run {best} bits (PRBS-31's is 31): run the eye scan on a PRBS, not on this pattern")
    if not 1 / 8 <= ones <= 7 / 8:
        notes.append(f"{100 * ones:.1f} % ones: the loopback checker needs 1/8-7/8 to lock")
    if len(bits) % 40:
        notes.append(f"{len(bits)} bits is not a multiple of 40: fine for the player (any length)")
    return notes


def cmd_start(d, a):
    r = d.start(a.at, a.count)
    print(f"start armed ({a.at}) at count {r['count']}")


def cmd_txen(d, a):
    r = d.call("TXEN", on=1 if a.state == "on" else 0, force=1 if a.force else 0, pod=1 if a.pod else 0)
    print(f"TX_EN {a.state}: pin {r['pod_status'] & 1}" + (" (and the pMCU's output enable)" if a.pod else ""))


def cmd_band(d, a):
    import podi2c
    if a.channel is None:
        snap = podi2c.decode(d.pod_snapshot())
        print("bands: A {A}, B {B}".format(**snap["bands"]))
        return
    mask = {"A": 1, "B": 2, "BOTH": 3}[a.channel.upper()]
    code = podi2c.BANDS.index(podi2c.band_name(a.band))
    r = d.call("BAND", mask=mask, code=code, timeout=1.0)
    print("bands now: A {A}, B {B}".format(**podi2c.band_names(r["driven"])))


def cmd_loopback(d, a):
    lanes = lanes_of(a)
    m = sum(1 << l for l in lanes)
    act = "relock" if a.relock else "clear" if (a.clear or a.seconds) else "read"
    r = d.call("LOOPBACK", lanes=m, action=proto.LOOPBACK_ACTIONS[act])
    if a.seconds:
        time.sleep(a.seconds)
        r = d.call("LOOPBACK", lanes=m, action=0)
    for ln in lanes:
        lag = r[f"lane{ln}_lag"]
        bits, errs = r[f"lane{ln}_bits"], r[f"lane{ln}_errors"]
        ber = f"BER {errs / bits:.2e}" if bits and errs else (f"BER < {3 / bits:.1e} (95 %)" if bits else "")
        print(f"lane {ln}: {['idle', 'search', 'locked', '?'][lag >> 16 & 3]}"
              f"{' inverted' if lag >> 18 & 1 else ''}, lag {lag & 0xffff} bits, {errs} errors in {bits} bits {ber}, "
              f"{r[f'lane{ln}_events'] & 0xffff} lock losses")


def cmd_pps(d, a):
    last = None
    for k in range(max(1, a.count)):
        r = d.call("PPS", clear=3 if (a.clear and k == 0) else 0,
                   falling=0 if a.falling is None else (3 if a.falling else 0))
        for nm, tag in (("GPSDO 1PPS", "g"), ("F9P TIMEPULSE", "f")):
            e = r[f"{tag}_edge"]
            print(f"{nm:14s}: edge {r[f'{tag}_n']}: count {e >> 2} + {e & 3}/4 (sample {40 * (e >> 2) + 10 * (e & 3)}), "
                  f"interval {r[f'{tag}_interval']} quarters; lanes at detection {r[f'{tag}_pos0'] & 0xfffff}, "
                  f"{r[f'{tag}_pos1'] & 0xfffff}")
        if k + 1 < a.count:
            time.sleep(1.0)


def cmd_tx(d, a):
    for ln in lanes_of(a):
        d.lane(ln, "pattern" if not getattr(a, "source", None) else a.source, txpol=a.txpol or 0, rxpol=a.rxpol or 0)


def fmt_applied(v):
    """The delay word as the TCA6416A's pins read it (0 while the chip is not driven); 0xFFFF: the read had no ACK."""
    return "unreadable (U107 did not answer)" if v == 0xFFFF else str(v)


def cmd_delay(d, a):
    if a.value is None and a.enable is None:
        s = d.status()
        print(f"delay {fmt_applied(s['delay_applied'])}")
        return
    en = {"off": 0, "checked": 1, "force": 2, None: 3}[a.enable]
    r = d.call("DELAY", value=a.value if a.value is not None else d.status()["delay_value"], enable=en)
    print(f"delay {fmt_applied(r['applied'])} ({'driven' if r['enabled'] else 'not driven: the expander U107 all inputs'})")


def cmd_eyescan(d, a):
    lanes = sum(1 << l for l in LANES[a.lanes])
    r = d.eyescan(a.start, a.stop, a.step, lanes, a.apply, a.enable_tx, a.settle_us, a.dwell_us, a.prbs)
    line = {0: "", 1: ""}
    for st in r["steps"]:
        for ln in (0, 1):
            if not lanes >> ln & 1:
                continue
            ch = "?" if not st["locked"] >> ln & 1 else ("." if st["err"][ln] == 0 else "x")
            line[ln] += ch
    print("steps (one character each, '.' no errors, 'x' errors, '?' not locked), "
          f"{a.start}..{a.stop} by {a.step}:")
    for ln in (0, 1):
        if lanes >> ln & 1:
            print(f"  lane {ln}  {line[ln]}")
            lags = sorted(set(st["lag"][ln] for st in r["steps"] if st["locked"] >> ln & 1 and st["err"][ln] == 0))
            print(f"          lags seen where clean: {', '.join(map(str, lags)) or 'none'}")
    if r["found"] & 1:
        print(f"widest window clean on {'both lanes' if lanes == 3 else 'the lane'}: {r['lo']}-{r['hi']} "
              f"({(r['hi'] - r['lo']) // a.step + 1} steps); centre {r['best']}" + (" (applied)" if a.apply else ""))
    else:
        print("no step was clean on every selected lane")
    if r["found"] & 2:
        print("note: the DCU re-initialised during the scan (a TX PLL loss of lock): restart the players")
    if a.csv:
        with open(a.csv, "w") as f:
            f.write("value,locked0,err0,lag0,locked1,err1,lag1,bits\n")
            for st in r["steps"]:
                f.write(f"{st['value']},{st['locked'] & 1},{st['err'][0]},{st['lag'][0]},{st['locked'] >> 1 & 1},"
                        f"{st['err'][1]},{st['lag'][1]},{st['bits']}\n")
    return r


def cmd_rxsel(d, a):
    d.call("RXSEL", rx_sel=1 if a.mode == "gnss" else 0, gnss_en=1 if (a.gnss_en or a.mode == "gnss") else 0)
    print(f"RX_SEL {a.mode}")


def cmd_capture(d, a):
    if a.action == "start":
        di = proto.DECIMS.index(a.decim)
        if a.source == "ddc":
            fs = d.info()["linerate_mbps"] * 1e6
            dt = ddc_dtheta(fs, a.fc)
            r = d.call("DDC", enable=sum(1 << l for l in LANES[a.lanes]), shift=a.shift, dtheta0=dt, dtheta1=dt)
            if not r["present"]:
                sys.exit("this build has no DDC")
        r = d.call("CAP_START", lanes=sum(1 << l for l in LANES[a.lanes]), decim=di, trigger=proto.START_MODES[a.trigger],
                   source=1 if a.source == "ddc" else 0, words=a.words, target=a.count)
        if a.source == "ddc":
            print(f"capture armed: {a.words} words ({r['bytes_per_lane']} bytes) a lane of the DDC at "
                  f"{a.fc / 1e6:.3f} MHz: 4-bit I/Q, 5 samples a word, 12.5 MS/s at 5 Gb/s")
        else:
            print(f"capture armed: {a.words} words ({r['bytes_per_lane']} bytes) a lane, 1 sample in {a.decim} "
                  f"({5000 / a.decim:g} MS/s at 5 Gb/s)")
    elif a.action == "status":
        r = d.call("CAP_STATUS")
        print(f"state 0x{r['state']:x}, start count {r['start_count']} (sample {40 * r['start_count']}), "
              f"DMA beats {r['dma0']}, {r['dma1']}, words {r['words']}, decim {r['decim']}")
    elif a.action == "read":
        r = d.call("CAP_STATUS")
        n = a.bytes or 5 * r["words"]
        data = d.capture_read(int(a.lane), n)
        open(a.out, "wb").write(data)
        print(f"lane {a.lane}: {n} bytes to {a.out}: sample i at byte i // 8, bit i % 8; sample 0 is RX sample "
              f"{40 * r['start_count']}, then 1 in {r['decim']}")


def ddc_dtheta(fs, fc):
    """The DDC's NCO step for a channel at fc (cores/ddc.py dtheta): 2^32 frac(40 fc / fs)."""
    return round(((40 * fc / fs) % 1.0) * (1 << 32)) & 0xffffffff


GNSS = {"L1": 1575.42e6, "B1I": 1561.098e6, "G1": 1602.0e6}


CFG_FMT = proto.fmt(proto.CONFIG)
CFG_NAMES = [n for n, c in proto.CONFIG if not c.endswith("x")]


def cfg_get(d):
    raw = d.call("CFG_GET")["cfg"]
    return dict(zip(CFG_NAMES, struct.unpack(CFG_FMT, raw[:struct.calcsize(CFG_FMT)])))


def cfg_put(d, c):
    d.call("CFG_SET", cfg=struct.pack(CFG_FMT, *[c[n] for n in CFG_NAMES]))


def cmd_config(d, a):
    c = cfg_get(d)
    if a.action == "set":
        for kv in a.items:
            k, v = kv.split("=", 1)
            if k not in c:
                sys.exit(f"no config field {k}: {', '.join(CFG_NAMES)}")
            if k in ("ip", "netmask", "gateway", "eb_ip"):
                c[k] = int(ipaddress.IPv4Address(v))
            elif k in ("mac", "eb_mac"):
                c[k] = bytes(int(x, 16) for x in v.split(":"))
            else:
                c[k] = int(v, 0)
        cfg_put(d, c)
    elif a.action == "save":
        d.call("CFG_SAVE", timeout=3.0)
        print("saved to flash")
        return
    for k in CFG_NAMES:
        v = c[k]
        if k in ("ip", "netmask", "gateway", "eb_ip"):
            v = ip_str(v)
        elif k in ("mac", "eb_mac"):
            v = mac_str(v)
        print(f"{k:16s} {v}")


def cmd_rd(d, a):
    r = d.call("REG_READ", addr=int(a.addr, 0), n=a.n)
    for i in range(a.n):
        print(f"0x{int(a.addr, 0) + 4 * i:08x}: 0x{struct.unpack_from('<I', r['words'], 4 * i)[0]:08x}")


def cmd_wr(d, a):
    d.call("REG_WRITE", addr=int(a.addr, 0), value=int(a.value, 0))


DCU_DUMP = [  # (sel, address, name, bits): TN-02206 Appendix A status registers worth reading at bring-up
    (2, 0x25, "DL_25 TX PLL", {7: "PLOL (loss of lock)", 6: "lock obtained"}),
    (0, 0x30, "CH_30 ch0 PCS", {0: "TX bridge FIFO error", 1: "RX bridge FIFO error", 4: "parallel FIFO error"}),
    (0, 0x36, "CH_36 ch0 SerDes", {0: "CDR locked to data", 1: "CDR loss of lock", 4: "signal present", 5: "LOS"}),
    (0, 0x37, "CH_37 ch0 DCO", {4: "freq. acquisition done", 5: "acquisition error (>300 ppm)",
                                6: "calibration done", 7: "calibration error"}),
    (1, 0x30, "CH_30 ch1 PCS", {0: "TX bridge FIFO error", 1: "RX bridge FIFO error", 4: "parallel FIFO error"}),
    (1, 0x36, "CH_36 ch1 SerDes", {0: "CDR locked to data", 1: "CDR loss of lock", 4: "signal present", 5: "LOS"}),
    (1, 0x37, "CH_37 ch1 DCO", {4: "freq. acquisition done", 5: "acquisition error (>300 ppm)",
                                6: "calibration done", 7: "calibration error"}),
]


def cmd_dcu(d, a):
    if a.action == "dump":
        for sel, adr, name, bits in DCU_DUMP:
            v = d.call("DCU", action=2, sel=sel, adr=adr)["value"]
            print(f"{name:18s} 0x{v:02x}: " + (", ".join(t for b, t in sorted(bits.items()) if v >> b & 1) or "-"))
        return
    if a.action == "restart":
        d.call("DCU", action=0)
    elif a.action == "rx":
        d.call("DCU", action=1, sel=3)
    else:
        r = d.call("DCU", action=2 if a.data is None else 3, sel=int(a.sel), adr=int(a.adr, 0),
                   data=int(a.data, 0) if a.data else 0)
        print(f"SCI {['ch0', 'ch1', 'dual'][int(a.sel)]} 0x{int(a.adr, 0):02x} = 0x{r['value']:02x}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-H", "--host", default=DEFAULT_HOST)
    ap.add_argument("-P", "--port", type=int, default=DEFAULT_PORT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("--pod", action="store_true"); p.set_defaults(fn=cmd_info)
    sub.add_parser("status").set_defaults(fn=lambda d, a: print("\n".join(fmt_status(d.status()))))
    sub.add_parser("pod").set_defaults(fn=cmd_pod)
    p = sub.add_parser("pattern")
    p.add_argument("action", choices=["load", "prbs", "zeros", "status", "slots", "flash", "phase"])
    p.add_argument("arg", nargs="?")
    p.add_argument("-l", "--lane", choices=["0", "1", "both"], default="both")
    p.add_argument("--p0", type=int, default=0)
    p.add_argument("--save", type=int, help="also store in this flash slot")
    p.set_defaults(fn=cmd_pattern)
    p = sub.add_parser("start"); p.add_argument("--at", choices=list(proto.START_MODES), default="now")
    p.add_argument("--count", type=int, default=0); p.set_defaults(fn=cmd_start)
    sub.add_parser("stop").set_defaults(fn=lambda d, a: d.call("STOP"))
    sub.add_parser("reset").set_defaults(fn=lambda d, a: d.call("DCU", action=0))
    p = sub.add_parser("txen"); p.add_argument("state", choices=["on", "off"])
    p.add_argument("--force", action="store_true"); p.add_argument("--pod", action="store_true")
    p.set_defaults(fn=cmd_txen)
    p = sub.add_parser("band"); p.add_argument("channel", nargs="?", choices=["A", "B", "both", "a", "b"])
    p.add_argument("band", nargs="?"); p.set_defaults(fn=cmd_band)
    p = sub.add_parser("loopback"); p.add_argument("-l", "--lane", choices=["0", "1", "both"], default="both")
    p.add_argument("-t", "--seconds", type=float, default=0.0)
    p.add_argument("--clear", action="store_true"); p.add_argument("--relock", action="store_true")
    p.set_defaults(fn=cmd_loopback)
    p = sub.add_parser("pps"); p.add_argument("-n", "--count", type=int, default=1)
    p.add_argument("--falling", type=int, choices=[0, 1]); p.add_argument("--clear", action="store_true")
    p.set_defaults(fn=cmd_pps)
    p = sub.add_parser("tx"); p.add_argument("-l", "--lane", choices=["0", "1", "both"], default="both")
    p.add_argument("--txpol", type=int, choices=[0, 1]); p.add_argument("--rxpol", type=int, choices=[0, 1])
    p.add_argument("--source", choices=list(proto.SOURCES)); p.set_defaults(fn=cmd_tx)
    p = sub.add_parser("delay"); p.add_argument("value", nargs="?", type=int)
    p.add_argument("--enable", choices=["off", "checked", "force"],
                   help="the chip's lines (its TCA6416A's ports): off (inputs, pulled low), checked (on if the pMCU's "
                        "PLL is locked), force"); p.set_defaults(fn=cmd_delay)
    p = sub.add_parser("eyescan")
    p.add_argument("--start", type=int, default=480); p.add_argument("--stop", type=int, default=543)
    p.add_argument("--step", type=int, default=1); p.add_argument("--lanes", choices=["0", "1", "both"], default="both")
    p.add_argument("--apply", action="store_true"); p.add_argument("--enable-tx", action="store_true")
    p.add_argument("--settle-us", type=int, default=2000); p.add_argument("--dwell-us", type=int, default=5000)
    p.add_argument("--prbs", type=int, default=31, choices=[7, 15, 31]); p.add_argument("--csv")
    p.set_defaults(fn=cmd_eyescan)
    p = sub.add_parser("rxsel"); p.add_argument("mode", choices=["loopback", "gnss"])
    p.add_argument("--gnss-en", action="store_true"); p.set_defaults(fn=cmd_rxsel)
    p = sub.add_parser("capture"); p.add_argument("action", choices=["start", "status", "read"])
    p.add_argument("--lanes", choices=["0", "1", "both"], default="both")
    p.add_argument("--decim", type=int, default=20, choices=proto.DECIMS)
    p.add_argument("--words", type=int, default=2048); p.add_argument("--trigger", choices=list(proto.START_MODES), default="now")
    p.add_argument("--count", type=int, default=0)
    p.add_argument("-l", "--lane", choices=["0", "1"], default="0"); p.add_argument("-o", "--out", default="capture.bin")
    p.add_argument("--bytes", type=int)
    p.add_argument("--source", choices=["raw", "ddc"], default="raw")
    p.add_argument("--fc", type=lambda v: GNSS[v] if v in GNSS else float(v), default=GNSS["L1"],
                   help="DDC centre: L1, B1I, G1 or Hz (within about +-30 MHz of L1: the stage-1 window)")
    p.add_argument("--shift", type=int, default=21)
    p.set_defaults(fn=cmd_capture)
    p = sub.add_parser("config"); p.add_argument("action", nargs="?", choices=["show", "set", "save"], default="show")
    p.add_argument("items", nargs="*"); p.set_defaults(fn=cmd_config)
    p = sub.add_parser("rd"); p.add_argument("addr"); p.add_argument("n", nargs="?", type=int, default=1)
    p.set_defaults(fn=cmd_rd)
    p = sub.add_parser("wr"); p.add_argument("addr"); p.add_argument("value"); p.set_defaults(fn=cmd_wr)
    p = sub.add_parser("dcu"); p.add_argument("action", choices=["restart", "rx", "sci", "dump"])
    p.add_argument("sel", nargs="?", default="0"); p.add_argument("adr", nargs="?", default="0")
    p.add_argument("data", nargs="?"); p.set_defaults(fn=cmd_dcu)
    sub.add_parser("reboot").set_defaults(fn=lambda d, a: d.call("REBOOT"))
    p = sub.add_parser("clocks"); p.add_argument("--pps", choices=["gpsdo", "f9p"]); p.set_defaults(fn=cmd_clocks)
    p = sub.add_parser("trig"); p.add_argument("source", choices=list(proto.TRIG_SOURCES))
    p.add_argument("--invert", action="store_true"); p.add_argument("--level", type=int, default=0)
    p.add_argument("--width", type=int, default=125); p.set_defaults(fn=cmd_trig)
    p = sub.add_parser("monitor"); p.add_argument("--fc", type=float, default=800.0, help="centre, MHz")
    p.add_argument("--sweep", type=float, nargs=3, metavar=("START", "STOP", "STEP"), help="MHz")
    p.add_argument("--periods", type=int, default=64); p.add_argument("--source", choices=list(proto.MON_SOURCES),
                                                                       default="mon")
    p.add_argument("--ref", choices=["tx0", "tx1", "none"], default="tx0"); p.add_argument("--lane", type=int, default=0)
    p.add_argument("--chan", default="A", choices=["A", "B", "a", "b"]); p.add_argument("--shift", type=int, default=12)
    p.add_argument("--csv"); p.add_argument("--plot"); p.add_argument("--top", type=int, default=12)
    p.set_defaults(fn=cmd_monitor)
    sub.add_parser("pmcu-reset").set_defaults(fn=cmd_pmcu_reset)
    p = sub.add_parser("alert-usb"); p.add_argument("state", choices=["on", "off"])
    p.add_argument("--save", action="store_true"); p.set_defaults(fn=cmd_alert_usb)
    p = sub.add_parser("alert"); p.add_argument("--clear", action="store_true"); p.set_defaults(fn=cmd_alert)
    p = sub.add_parser("memcheck"); p.add_argument("--repair", action="store_true"); p.set_defaults(fn=cmd_memcheck)
    p = sub.add_parser("monsel"); p.add_argument("chan", choices=["A", "B", "a", "b"]); p.set_defaults(fn=cmd_monsel)
    p = sub.add_parser("dcu1tx"); p.add_argument("source", choices=["zeros", "lane0", "lane1"])
    p.add_argument("--idle", action="store_true"); p.set_defaults(fn=cmd_dcu1tx)
    p = sub.add_parser("wdt"); p.add_argument("action", nargs="?", choices=["status", "arm", "disarm", "stop"],
                                              default="status")
    p.add_argument("--save", action="store_true", help="also store CAL_WDT_ARM in the pMCU (arm or disarm)")
    p.set_defaults(fn=lambda d, a: cmd_wdt(d, argparse.Namespace(action="read" if a.action == "status" else a.action,
                                                                 save=a.save)))
    p = sub.add_parser("flash"); p.add_argument("action", nargs="?", choices=["status", "protect"], default="status")
    p.set_defaults(fn=cmd_flash)
    p = sub.add_parser("pmcu-image"); p.add_argument("action", nargs="?", choices=["status", "load", "pack"],
                                                     default="status")
    p.add_argument("file", nargs="?"); p.add_argument("--save", action="store_true")
    p.add_argument("-o", "--out", help="pack: the region's file to write"); p.set_defaults(fn=cmd_pmcu_image)
    p = sub.add_parser("pmcu-flash"); p.add_argument("file", nargs="?")
    p.add_argument("--source", choices=list(proto.RECOVER_SOURCES)); p.add_argument("--save", action="store_true")
    p.add_argument("--no-verify", action="store_true"); p.add_argument("--stay", action="store_true")
    p.add_argument("--force", action="store_true", help="skip the vector-table check"); p.set_defaults(fn=cmd_pmcu_flash)
    p = sub.add_parser("pmcu-boot"); p.add_argument("action", choices=["probe", "enter", "exit", "read", "erase"])
    p.add_argument("args", nargs="*"); p.add_argument("--method", choices=["auto", "key", "pin", "reset", "go"])
    p.set_defaults(fn=cmd_pmcu_boot)
    a = ap.parse_args(argv)
    if a.cmd == "pmcu-image" and a.action == "pack":
        return cmd_pmcu_image(None, a)
    d = Device(a.host, a.port)
    try:
        return a.fn(d, a)
    except DeviceError as e:
        sys.exit(f"error: {e}")
    finally:
        d.sock.close()


if __name__ == "__main__":
    main()
