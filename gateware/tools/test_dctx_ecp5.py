#!/usr/bin/env python3
"""Tests of the host tool and the firmware's command server, with no board.

    python3 tools/test_dctx_ecp5.py            (builds firmware/sim/sim_device with gcc first)

Unit tests: the pattern packing (tools/patlib.py) against a bit-by-bit reference, the protocol's packing, the C
header's agreement with tools/proto.py, the config record, the pod telemetry decoding.

Simulated-device tests: the firmware's real command server (firmware/cmd.c, patterns.c, eyescan.c, config.c, pmcu.c)
compiled for the PC on a model of the board (firmware/sim/hw_sim.c), answering UDP on 127.0.0.1; the real host
tool (dctx_ecp5.Device and its command functions) talks to it.  Among other things they prove that the C
packing of a pattern into the RAM equals tools/patlib.py's, word for word, for CHORD_5g.txt and an odd length.
"""
import binascii, io, os, random, struct, subprocess, sys, time, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import patlib, proto, dctx_ecp5, podi2c

SIMDIR = os.path.join(GW, "firmware", "sim")
PATTERNS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sim"))   # this repo's copy (synced from the pod)




def readtext(fn):
    with open(fn) as f:
        return f.read()

class TestPatlib(unittest.TestCase):
    def test_ram_words_reference(self):
        rnd = random.Random(1)
        for n in [40, 41, 79, 80, 81, 997, 25600]:
            bits = [rnd.getrandbits(1) for _ in range(n)]
            k, r, words = patlib.ram_words(bits)
            self.assertEqual((k, r), divmod(n, 40))
            self.assertEqual(len(words), k + 2)
            stream = [bits[i % n] for i in range(40 * (k + 2))]
            for w, v in enumerate(words):
                self.assertEqual(patlib.word_bits(v), stream[40 * w: 40 * w + 40])

    def test_pack_roundtrip(self):
        bits = [1, 0, 0, 1, 1, 1, 0, 1, 0, 1, 1]
        self.assertEqual(patlib.unpack_bytes(patlib.pack_bytes(bits), len(bits)), bits)
        self.assertEqual(patlib.pack_bytes([1, 0, 0, 0, 0, 0, 0, 0, 0, 1]), bytes([1, 2]))   # LSB first

    def test_read_pattern_files(self):
        fn = os.path.join(PATTERNS, "patterns_instrument", "CHORD_5g.txt")
        b = patlib.read_pattern(fn)
        self.assertEqual(len(b), 25600)
        self.assertEqual(b, [int(c) for c in readtext(fn) if c in "01"])  # the file's characters, in order

    def test_capacity(self):
        self.assertEqual(patlib.capacity_bits(10240), 409559)
        self.assertEqual(patlib.start_qs(12345, 25600), (308, 25))
        with self.assertRaises(ValueError):
            patlib.start_qs(25600, 25600)


class TestProto(unittest.TestCase):
    def test_header_generated_matches(self):
        """firmware/proto.h must be what tools/proto.py generates now (one source of truth)."""
        self.assertEqual(readtext(os.path.join(GW, "firmware", "proto.h")), proto.c_header())

    def test_pack(self):
        p = proto.pack("REG_WRITE", 7, addr=0xf0001000, value=0x12345678)
        self.assertEqual(p, bytes([0xDC, 1, 0x04, 0]) + struct.pack("<III", 7, 0xf0001000, 0x12345678))

    def test_reply(self):
        body = struct.pack("<HH", 0x000E, 0x000E)
        data = struct.pack(proto.RHDR, 0xDC, 1, 0x32 | 0x80, 0, 9, 0) + body
        r = proto.unpack_reply("BAND", data)
        self.assertEqual((r["band"], r["driven"], r["seq"]), (14, 14, 9))

    def test_config_size(self):
        self.assertEqual(struct.calcsize(proto.fmt(proto.CONFIG)), 76)      # 72 + alert_usb_limit and its pad


class TestPod(unittest.TestCase):
    def test_decode_band(self):
        snap = bytearray(128)
        snap[0:4] = struct.pack("<I", podi2c.POD_ID)
        snap[0x5C] = 0x0E
        d = podi2c.decode(snap)
        self.assertEqual(d["bands"], {"A": "C", "B": "D"})


class SimDevice(object):
    def __init__(self, uid=None):
        subprocess.check_call(["make", "-s", "-C", SIMDIR], stdout=subprocess.DEVNULL)
        self.p = subprocess.Popen([os.path.join(SIMDIR, "sim_device"), "0"], stdout=subprocess.PIPE, text=True,
                                  env=dict(os.environ, **({"SIM_FLASH_UID": uid} if uid else {})))
        line = self.p.stdout.readline()
        self.port = int(line.split()[1])

    def close(self):
        self.p.terminate()
        self.p.wait()
        self.p.stdout.close()


class TestAddresses(unittest.TestCase):
    def macs(self, uid):
        sim = SimDevice(uid)
        try:
            i = dctx_ecp5.Device("127.0.0.1", sim.port, timeout=1.0).info()
            return bytes(i["mac"]), bytes(i["eb_mac"])
        finally:
            sim.close()

    def test_two_boards_differ(self):
        """Two boards fresh from the order, on one network: four addresses, all different, all locally administered."""
        a, b = self.macs("D268A83F1B2C4E51"), self.macs("D268A83F1B2C4E52")
        self.assertEqual(len({*a, *b}), 4)
        for m in a + b:
            self.assertEqual(m[0] & 3, 2)
        self.assertEqual(a, self.macs("D268A83F1B2C4E51"))               # and the same after a power cycle

    def test_no_number(self):
        """A flash that gives no number: the fixed addresses, as before."""
        self.assertEqual(self.macs(None), (bytes.fromhex("020000DCE500"), bytes.fromhex("020000DCE501")))


class TestSimDevice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = SimDevice()
        cls.d = dctx_ecp5.Device("127.0.0.1", cls.sim.port, timeout=1.0)
        import tempfile
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = cls._tmp.name

    @classmethod
    def tearDownClass(cls):
        cls.d.sock.close()
        cls.sim.close()
        cls._tmp.cleanup()

    def run_cli(self, *args):
        f = io.StringIO()
        with redirect_stdout(f):
            dctx_ecp5.main(["-H", "127.0.0.1", "-P", str(self.sim.port)] + list(args))
        return f.getvalue()

    def ram(self, lane, nwords):
        """The lane's RAM words through the simulation's debug window (hw_sim.c)."""
        out = []
        base = 0x90000000 + lane * 0x100000
        for w0 in range(0, nwords, 160):
            n = min(160, nwords - w0)
            r = self.d.call("REG_READ", addr=base + 8 * w0, n=2 * n)
            v = struct.unpack(f"<{2 * n}I", r["words"])
            out += [v[2 * i] | (v[2 * i + 1] << 32) for i in range(n)]
        return out

    def test_info(self):
        i = self.d.info()
        self.assertEqual(i["id"], 0x45354344)
        self.assertEqual(i["linerate_mbps"], 5000)
        self.assertIn("SIMULATION", i["ident"])
        out = self.run_cli("info")
        self.assertIn("5000 Mb/s from 312.5 MHz", out)

    def test_pattern_chord_c_matches_python(self):
        bits = patlib.read_pattern(os.path.join(PATTERNS, "patterns_instrument", "CHORD_5g.txt"))
        r = self.d.load_pattern(0, bits, p0=12345)
        k, rr, words = patlib.ram_words(bits)
        self.assertEqual((r["k"], r["r"], r["words"], r["verify_errors"]), (k, rr, k + 2, 0))
        self.assertEqual(self.ram(0, len(words)), words)

    def test_pattern_odd_length_lane1(self):
        rnd = random.Random(5)
        bits = [rnd.getrandbits(1) for _ in range(12345)]
        r = self.d.load_pattern(1, bits, p0=7)
        k, rr, words = patlib.ram_words(bits)
        self.assertEqual((r["k"], r["r"]), (k, rr))
        self.assertEqual(self.ram(1, len(words)), words)

    def test_pattern_bad_crc(self):
        bits = [1, 0] * 50
        self.d.call("PAT_BEGIN", lane=0, save=0, slot=proto.NO_SLOT, nbits=len(bits), p0=0)
        self.d.call("PAT_DATA", lane=0, offset=0, data=patlib.pack_bytes(bits))
        r = self.d.call("PAT_COMMIT", lane=0, crc32=1, check=False)
        self.assertEqual(r["status_name"], "CRC_ERROR")

    def test_pattern_too_long(self):
        r = self.d.call("PAT_BEGIN", lane=0, save=0, slot=proto.NO_SLOT, nbits=500000, p0=0, check=False)
        self.assertEqual(r["status_name"], "TOO_LONG")

    def test_pattern_flash_slot(self):
        bits = patlib.read_pattern(os.path.join(PATTERNS, "patterns_edge", "C_5.txt"))
        self.d.load_pattern(0, bits, p0=0, save_slot=3)
        out = self.run_cli("pattern", "slots")
        self.assertIn("slot   3:    8000 bits", out)
        self.d.lane(1, "prbs")
        r = self.d.call("PAT_FLASH", lane=1, slot=3, p0=100, timeout=3.0)
        self.assertEqual((r["nbits"], r["verify_errors"]), (8000, 0))
        self.assertEqual(self.ram(1, 202), patlib.ram_words(bits)[2])

    def test_start_and_status(self):
        out = self.run_cli("start", "--at", "pps")
        self.assertIn("start armed (pps)", out)
        s = self.d.status()
        self.assertEqual(s["n_starts"] >= 1, True)
        self.assertIn("lane 0", "\n".join(dctx_ecp5.fmt_status(s)))

    def test_band_waits_for_driven(self):
        out = self.run_cli("band", "A", "B")
        self.assertIn("bands now: A B, B D", out)
        out = self.run_cli("band", "both", "C")
        self.assertIn("A C, B C", out)

    def test_txen_pod(self):
        self.run_cli("txen", "on", "--pod")
        ctl = struct.unpack("<H", self.d.pod_read(0x4008, 2))[0]
        self.assertEqual(ctl & 1, 1)
        self.run_cli("txen", "off", "--pod")
        ctl = struct.unpack("<H", self.d.pod_read(0x4008, 2))[0]
        self.assertEqual(ctl & 1, 0)

    def test_pod_telemetry(self):
        out = self.run_cli("pod")
        self.assertIn("ID 0x44434852", out)

    def test_repeated_seq_not_acted_twice(self):
        before = self.d.call("REG_READ", addr=0x9F000000, n=1)["words"]
        seq = 0x55aa55aa
        pkt = proto.pack("POD_WRITE", seq, sub=0x4010, n=2, data=b"\x10\x00")
        for _ in range(3):                         # the same request three times: a lost reply, retried
            self.d.sock.sendto(pkt, self.d.addr)
            self.d.sock.settimeout(1.0)
            data, _ = self.d.sock.recvfrom(2048)
            self.assertEqual(proto.unpack_reply("POD_WRITE", data)["status"], 0)
        after = self.d.call("REG_READ", addr=0x9F000000, n=1)["words"]
        self.assertEqual(struct.unpack("<I", after)[0] - struct.unpack("<I", before)[0], 1)

    def test_eyescan_centres_both_lanes(self):
        """The model's eyes: lane 0 clean at 498-512 (+20 k), lane 1 at 501-515: both at 501-512, centre 506."""
        f = io.StringIO()
        with redirect_stdout(f):
            dctx_ecp5.main(["-H", "127.0.0.1", "-P", str(self.sim.port), "eyescan", "--start", "490", "--stop",
                            "529", "--apply", "--enable-tx"])
        out = f.getvalue()
        self.assertIn("widest window clean on both lanes: 501-512", out)
        self.assertIn("centre 506 (applied)", out)
        self.assertEqual(self.d.status()["delay_applied"], 506)
        self.assertIn("lags seen where clean: 519, 520, 521", out)  # each eye is the next bit

    def counter(self, addr):
        return struct.unpack("<I", self.d.call("REG_READ", addr=addr, n=1)["words"])[0]

    def test_eyescan_keeps_burst_off_the_jacks(self):
        """Row A and full attenuation on both channels before TX goes on; the requested band and attenuation after."""
        self.run_cli("band", "A", "B")
        self.run_cli("band", "B", "D")
        self.d.call("POD_WRITE", sub=0x4010, n=2, data=struct.pack("<H", 40))
        self.d.call("POD_WRITE", sub=0x4012, n=2, data=struct.pack("<H", 44))
        band_a, atten_max, unguarded = (self.counter(0x9F000004), self.counter(0x9F000008), self.counter(0x9F00000C))
        r = self.d.eyescan(490, 529, 1, lanes=3, apply=True, enable_tx=True)
        self.assertEqual(r["found"] & 5, 1)                         # a window, and the guard was set
        self.assertEqual(self.counter(0x9F000004) - band_a, 1)      # BAND = 0x0000 (row A, both) once
        self.assertEqual(self.counter(0x9F000008) - atten_max, 2)   # both attenuators to 127
        self.assertEqual(self.counter(0x9F00000C) - unguarded, 0)   # the pMCU's enable only while guarded
        driven = struct.unpack("<H", self.d.pod_read(0x405C, 2))[0]
        self.assertEqual(driven & 0xF, 0x1 | 0x3 << 2)              # back on A = row B, B = row D
        self.assertEqual(struct.unpack("<HH", self.d.pod_read(0x4010, 4)), (40, 44))

    def test_clocks_status_and_ppb(self):
        """Every clock in STATUS and CLOCKS; REF_MON's ppb over a run of PPS intervals (the model's is +20 ppb)."""
        self.d.call("REG_WRITE", addr=0x9F000100, value=17_000_000)        # 17 s of virtual time, polled
        s = self.d.status()
        self.assertEqual(s["clk_present"] & 0x3ffff, 0x3ffff)                # 8 present, 8 built, both PPS
        self.assertEqual(s["clk25_hz"], 25_000_000)
        self.assertEqual(s["dp_hz"], 125_000_000)
        self.assertEqual(s["p2c_hz"], 312_500_000)
        self.assertEqual(s["ref_mon_hz"], 10_000_000)
        self.assertEqual(s["mon_rx_hz_pps"], 250_000_000)
        self.assertTrue(15 <= s["ref_mon_ppb"] <= 25, s["ref_mon_ppb"])     # 3 counts in 1.6e8: +18.75
        self.assertEqual(s["clk25_ppb"], 0)
        r = dctx_ecp5.clocks(self.d, pps_sel=1)
        self.assertEqual(r["pps_sel"], 1)
        self.assertEqual(r["clocks"]["rx0"]["hz"], 250_000_000)
        self.assertEqual(r["clocks"]["rx0"]["scale"], 16)
        self.assertEqual(r["clocks"]["clk25"]["hz_pps"], 25_000_000)
        out = self.run_cli("clocks", "--pps", "gpsdo")
        self.assertIn("ref_mon", out)
        self.assertIn("REF_MON", self.run_cli("status"))

    def test_power_and_board_inputs(self):
        """The pMCU's power block (0x4100, cached once a second) and BUCK5_PG / IMU edges in STATUS."""
        s = self.d.status()
        self.assertEqual((s["power_source"], s["heater_cap_mw"], s["vin_mv"], s["v5_buck_ma"]), (2, 7200, 15800, 1730))
        self.assertLess(s["power_age_ms"], 2000)
        self.assertEqual(s["board_levels"] & 0x301, 0x301)
        out = self.run_cli("status")
        self.assertIn("the drone", out)
        self.assertIn("vin 15.800 V", out)

    def test_pmcu_reset_and_alert(self):
        self.d.call("DELAY", value=520, enable=1)
        r = self.d.call("PMCU_RESET", timeout=8.0)
        self.assertGreaterEqual(r["relock_ms"], 100)
        self.assertEqual(self.d.call("DELAY", value=0, enable=3)["enabled"], 1)   # the delay chip back on
        ctl = struct.unpack("<H", self.d.pod_read(0x4008, 2))[0]
        self.assertTrue(ctl & 0x400)                                              # CONTROL back to 0x07xx
        r = self.d.call("ALERT_USB", on=0)
        self.assertEqual(r["control"] & 0x400, 0)
        self.assertIn("on", self.run_cli("alert-usb", "on"))
        self.assertTrue(struct.unpack("<H", self.d.pod_read(0x4008, 2))[0] & 0x400)

    def test_p23_nothing_transmits_at_power_up(self):
        """P23: the defaults transmit nothing at boot, and CFG_SET refuses a config that would."""
        c = dctx_ecp5.cfg_get(self.d)
        self.assertEqual((c["boot_eyescan"], c["boot_txen"], c["boot_start_mode"]), (0, 0, 0xFF))
        for k, v in (("boot_eyescan", 1), ("boot_txen", 1), ("boot_start_mode", 0)):
            bad = dict(c)
            bad[k] = v
            r = self.d.call("CFG_SET", check=False, cfg=struct.pack(dctx_ecp5.CFG_FMT, *[bad[n] for n in dctx_ecp5.CFG_NAMES]))
            self.assertEqual(r["status_name"], "BAD_ARG", k)

    def test_p24_address(self):
        """P24: DHCP on by default; the fixed fallback 192.168.10.50 (the PC model has no DHCP server)."""
        c = dctx_ecp5.cfg_get(self.d)
        self.assertEqual(c["dhcp"], 1)
        i = self.d.info()
        self.assertEqual(dctx_ecp5.ip_str(i["ip"]), "192.168.10.50")
        self.assertEqual(i["net_dhcp"], 0)

    def test_trig(self):
        r = self.d.call("TRIG", source=2, invert=1, level=0, width=250)
        self.assertEqual(r["control"], 2 | 1 << 5 | 250 << 16)
        self.assertEqual(self.d.call("TRIG", check=False, source=9)["status_name"], "BAD_ARG")
        self.assertIn("pps", self.run_cli("trig", "pps", "--width", "125"))

    def test_monitor_line_ratio(self):
        """The monitor's lines against the TX reference: the model's path is 1200 bits of delay at half amplitude,
        so every strong line's ratio is -6.02 dB at a phase of -2 pi f 240 ns."""
        import numpy as np
        bits = patlib.read_pattern(os.path.join(PATTERNS, "patterns_instrument", "CHORD_5g.txt"))
        self.d.load_pattern(0, bits)
        mon = dctx_ecp5.monitor_run(self.d, 800e6, periods=32, source="mon")
        ref = dctx_ecp5.monitor_run(self.d, 800e6, periods=32, source="tx0")
        self.assertEqual((mon["samples"], mon["N"]), (64, 25600))
        self.assertLess(abs(mon["fc"] - 800e6), mon["grid"])
        f, X, m = dctx_ecp5.monitor_lines(mon)
        _, Xr, _ = dctx_ecp5.monitor_lines(ref)
        strong = np.abs(Xr) > 0.3 * np.abs(Xr).max()
        self.assertGreater(strong.sum(), 20)                                 # CHORD: a line every 195 kHz
        R = X[strong] / Xr[strong]
        expect = 0.5 * np.exp(-2j * np.pi * f[strong] * 1200 / 5e9)
        err = R / expect
        self.assertLess(np.abs(20 * np.log10(np.abs(err))).max(), 0.01)
        self.assertLess(np.abs(np.degrees(np.angle(err))).max(), 0.1)
        csv = os.path.join(self.tmp, "mon.csv")
        out = self.run_cli("monitor", "--fc", "800", "--periods", "8", "--csv", csv, "--plot",
                           os.path.join(self.tmp, "mon.png"))
        self.assertIn("ratio", out)
        try:
            import matplotlib                                                 # noqa: F401
            self.assertTrue(os.path.getsize(os.path.join(self.tmp, "mon.png")) > 1000)
        except ImportError:
            self.assertIn("no plot", out)
        self.assertEqual(len(readtext(csv).splitlines()), 1 + 64)

    def test_monitor_rejects_bad_period(self):
        r = self.d.call("MON_START", check=False, source=0, period_words=641, periods=4, coeffs=bytes(160))
        self.assertEqual(r["status_name"], "BAD_ARG")
        r = self.d.call("MON_START", check=False, source=0, period_words=640, periods=4, coeffs=bytes(10))
        self.assertEqual(r["status_name"], "BAD_ARG")

    def test_eyescan_single_lane(self):
        r = self.d.eyescan(490, 529, 1, lanes=2, apply=False, enable_tx=True)
        self.assertEqual((r["lo"], r["hi"]), (501, 515))

    def test_delay_enable_rules(self):
        r = self.d.call("DELAY", value=500, enable=0)              # off: the expander's ports all inputs
        self.assertEqual((r["enabled"], r["applied"]), (0, 0))       # pulled low: the chip sees D = 0
        r = self.d.call("EYESCAN", start=490, stop=495, step=1, lanes=3, apply=2, settle_us=2000, dwell_us=1000,
                        prbs=31, check=False, timeout=5.0)
        self.assertEqual(r["status_name"], "NOT_READY")             # no sweep with the chip held off
        r = self.d.call("DELAY", value=505, enable=1)              # on, since the model's pMCU reports PLL lock
        self.assertEqual((r["enabled"], r["applied"]), (1, 505))

    def tca(self):
        """The model's TCA6416A (U107) and MC100EP196B (firmware/sim/hw_sim.c): registers, pins, the applied word,
        and its counts of glitches, races, register writes and two-byte-sub-address transfers."""
        w = struct.unpack("<6I", self.d.call("REG_READ", addr=0x9F000200, n=6)["words"])
        return {"out": (w[0] & 0xFF, w[0] >> 8 & 0xFF), "cfg": (w[0] >> 16 & 0xFF, w[0] >> 24),
                "pins": (w[1] & 0xFF, w[1] >> 8 & 0xFF), "word": w[1] >> 16,
                "glitches": w[2], "races": w[3], "writes": w[4], "misuse": w[5]}

    def tca_log(self, since):
        """The expander's register writes after `since`: (register, value, the word the chip applies after it)."""
        n = self.tca()["writes"]
        self.assertLessEqual(n - since, 64)
        return [(v & 0xFF, v >> 8 & 0xFF, v >> 16 & 0x3FF)
                for v in (self.counter(0x9F000300 + 4 * (i % 64)) for i in range(since, n))]

    def tca_writes(self, since):
        return [(r, v) for r, v, _ in self.tca_log(since)]

    def test_delay_expander_order(self):
        """The delay word over I2C (README section 8).
        - The configuration is 0xFF (every port an input) before DELAY enable=1 and after enable=0, but P16 (MON_SEL,
          since 2026-11-27), an output once the expander has been driven (0xBF): the boot's enable drove it at 0,
          channel A.
        - An enable writes both output registers before the configuration, and only then raises LEN.
        - A set is D7-D0 (held), LEN low with D9-D8, LEN high; it never touches the configuration, and the chip
          never applies a mixed word (511 -> 512 does not pass 767).
        - After the expander's own power-on reset (outputs back to 0xFF), an enable still drives no port high."""
        r = self.d.call("DELAY", value=500, enable=0)
        t = self.tca()
        self.assertEqual((r["enabled"], t["cfg"], t["pins"], t["word"]), (0, (0xFF, 0xBF), (0, 0), 0))
        held = self.d.status()["delay_value"]                       # the word kept while off: the enable's
        n0 = t["writes"]
        r = self.d.call("DELAY", value=0x2A5, enable=1)
        self.assertEqual((r["enabled"], r["applied"]), (1, 0x2A5))
        hi = held >> 8 & 3
        self.assertEqual(self.tca_writes(n0), [
            (2, held & 0xFF), (3, hi),                # the enable: both outputs first (the held word, LEN low) ...
            (6, 0x00), (7, 0x00),                     # ... then the configuration: every port an output ...
            (3, hi | 0x04),                           # ... then LEN high, in a write of its own
            (2, 0xA5), (3, 0x02), (3, 0x06)])         # the set: D7-D0 (held), LEN low with D9-D8, LEN high
        t = self.tca()
        self.assertEqual((t["cfg"], t["word"], t["out"][1] & 0x1C), ((0, 0), 0x2A5, 0x04))   # LEN high, SETMIN/MAX 0
        n1 = t["writes"]
        self.d.call("DELAY", value=0x15A, enable=3)                 # a set on the driven chip
        self.assertEqual(self.tca_writes(n1), [(2, 0x5A), (3, 0x01), (3, 0x05)])
        self.assertEqual((self.tca()["word"], self.d.status()["delay_applied"]), (0x15A, 0x15A))
        self.d.call("DELAY", value=511, enable=3)
        n2 = self.tca()["writes"]
        self.d.call("DELAY", value=512, enable=3)                   # D9-D8 and D7-D0 all change
        self.assertEqual([w for *_, w in self.tca_log(n2)], [511, 512, 512])   # straight from 511 to 512
        r = self.d.call("DELAY", value=0x15A, enable=0)
        t = self.tca()
        self.assertEqual((r["enabled"], t["cfg"], t["word"]), (0, (0xFF, 0xBF), 0))         # undriven: D = 0
        self.d.call("REG_WRITE", addr=0x9F000104, value=1)          # the expander's power-on reset (+3V3_DLY cycled)
        t = self.tca()
        self.assertEqual((t["out"], t["cfg"]), ((0xFF, 0xFF), (0xFF, 0xFF)))
        r = self.d.call("DELAY", value=505, enable=1)
        t = self.tca()
        self.assertEqual((r["enabled"], r["applied"], t["word"], t["cfg"]), (1, 505, 505, (0, 0)))
        # since the model started (its boot enable included): no port driven with the power-up 1, no LEN edge
        # racing a D bit, and nothing sent to the expander with the pMCU's two-byte sub-addresses
        self.assertEqual((t["glitches"], t["races"], t["misuse"]), (0, 0, 0))

    def test_mon_sel_csr_to_channel(self):
        """MON_SEL on U107's P16 (the coordinator's item 4, 2026-11-27, with the polarity fix): the command's and the
        CSR's 0 is channel A and 1 channel B.  P16 drives the PE42540 U1402's V1 (V2 grounded; Table 5: V1 0 RF1, V1 1
        RF2), RF1 being channel A's post-filter tap and RF2 channel B's (gen/sch_telem.py); the model reads the switch
        from P16's pin.  The ball it replaced was driven inverted (CSR 0 gave channel B).
        - With the delay word driven and undriven, and back.
        - Every write of output port 1 (0x03) carries P16, so a delay set never moves the switch.
        - The delay word off leaves P16 an output (configuration 0xBF), the switch where it was.
        - After the expander's power-on reset P16 is an input (channel A, R1413); the next MON_SEL drives it again.
        - MON_START's mon_sel takes the same path.  No port driven with the power-up 1, no LEN race."""
        A, B = 0, 1
        chan = lambda: self.counter(0x9F000218)
        self.d.call("DELAY", value=505, enable=1)
        for sel in (B, A, B):
            r = self.d.call("MON_SEL", sel=sel)
            t = self.tca()
            self.assertEqual((r["sel"], r["applied"], chan(), t["pins"][1] >> 6 & 1), (sel, sel, sel, sel))
            self.assertEqual(t["cfg"], (0, 0))
            self.assertEqual(self.d.call("REG_READ", addr=0x9F000204, n=1)["words"][2:4],
                             struct.pack("<H", 505))                    # the delay word untouched
        n0 = self.tca()["writes"]
        self.d.call("DELAY", value=0x15A, enable=3)                     # a set with channel B selected
        w = self.tca_writes(n0)
        self.assertTrue(w and all(v & 0x40 for reg, v in w if reg == 3))
        self.assertEqual((chan(), self.tca()["word"]), (B, 0x15A))
        self.d.call("DELAY", value=0x15A, enable=0)                     # the delay word off: P16 stays driven
        t = self.tca()
        self.assertEqual((t["cfg"], t["word"], t["pins"][0], t["pins"][1] & 0xBF, chan()), ((0xFF, 0xBF), 0, 0, 0, B))
        r = self.d.call("MON_SEL", sel=A)
        self.assertEqual((r["applied"], chan(), self.tca()["cfg"]), (A, A, (0xFF, 0xBF)))
        r = self.d.call("MON_SEL", sel=B)
        self.assertEqual((r["applied"], chan()), (B, B))
        self.d.call("REG_WRITE", addr=0x9F000104, value=1)              # the expander's power-on reset
        self.assertEqual(chan(), A)                                     # P16 an input: R1413 holds V1 low
        r = self.d.call("MON_SEL", sel=B)
        self.assertEqual((r["applied"], chan(), self.tca()["cfg"]), (B, B, (0xFF, 0xBF)))
        self.assertIn("U107 P16 reads channel A", self.run_cli("monsel", "A"))
        self.assertEqual(chan(), A)
        r = self.d.call("MON_SEL", sel=2, check=False)
        self.assertEqual(r["status_name"], "BAD_ARG")
        self.d.call("DELAY", value=505, enable=1)
        self.assertEqual((chan(), self.tca()["cfg"]), (A, (0, 0)))
        for sel in (B, A):                                              # MON_START's mon_sel: the same switch
            self.d.call("MON_START", source=0, invert=0, lane=0, shift=12, mon_sel=sel, period_words=640, periods=4,
                        dtheta=0, coeffs=bytes(160))
            self.assertEqual(chan(), sel)
        t = self.tca()
        self.assertEqual((t["glitches"], t["races"], t["misuse"]), (0, 0, 0))

    def test_alert_poll(self):
        """ALERT_N's place (the coordinator's item 4, 2026-11-27: the ball is gone).  The firmware polls the pMCU's STATUS
        and ALERT_LATCH at 10 Hz (pmcu.c), collects the latch's bits and clears each one it read (the register's
        write-1-to-clear), counts the alerts begun (a poll finding bits after one that found none, as ALERT_N's falling
        edges), keeps them until ALERT clear=1, and reports them in STATUS's pod_status bits as ALERT_N's were."""
        self.d.call("ALERT", clear=1)
        self.d.call("REG_WRITE", addr=0x9F000100, value=300_000)
        r = self.d.call("ALERT")
        self.assertEqual((r["flags"] & 3, r["bits"]), (0, 0))
        self.assertTrue(r["flags"] & 4)                                 # answered
        c0, w0 = r["count"], self.counter(0x9F000110)
        self.d.call("REG_WRITE", addr=0x9F000108, value=0x0001)         # a one-off event: a lock loss
        self.d.call("REG_WRITE", addr=0x9F000100, value=300_000)        # 0.3 s of main loop
        r = self.d.call("ALERT")
        self.assertEqual((r["bits"], r["count"] - c0, r["flags"] & 3), (0x0001, 1, 2))   # seen; over (cleared)
        self.assertEqual((self.counter(0x9F000114), self.counter(0x9F000110) - w0), (0, 1))   # cleared, once
        s = self.d.status()
        self.assertEqual((s["pod_status"] >> 1 & 1, s["pod_status"] >> 2 & 1, s["pod_status"] >> 4 & 1,
                          s["pod_status"] >> 16), (1, 1, 1, r["count"]))
        self.d.call("REG_WRITE", addr=0x9F00010C, value=0x2000)         # a lasting one: the USB heater limit
        self.d.call("REG_WRITE", addr=0x9F000100, value=1_000_000)      # ten polls: one alert, active throughout
        r = self.d.call("ALERT")
        self.assertEqual((r["count"] - c0, r["flags"] & 1, r["bits"]), (2, 1, 0x2001))
        self.assertEqual(self.d.status()["pod_status"] >> 1 & 1, 0)    # "ALERT_N low"
        self.assertIn("ACTIVE", self.run_cli("alert"))
        self.d.call("REG_WRITE", addr=0x9F00010C, value=0)              # it ends
        self.d.call("REG_WRITE", addr=0x9F000100, value=300_000)
        r = self.d.call("ALERT", clear=1)
        self.assertEqual((r["count"] - c0, r["flags"] & 1, r["bits"]), (2, 0, 0x2001))
        r = self.d.call("ALERT")
        self.assertEqual((r["bits"], r["flags"] & 3), (0, 0))
        self.assertEqual(self.counter(0x9F000114), 0)

    def test_eyescan_tx_off_finds_nothing(self):
        self.run_cli("txen", "off")
        r = self.d.eyescan(490, 509, 1, lanes=3, apply=True, enable_tx=False)
        self.assertEqual(r["found"] & 1, 0)

    def test_capture_roundtrip(self):
        out = self.run_cli("capture", "start", "--words", "20001", "--decim", "20")
        self.assertIn("20001 words", out)
        st = self.d.call("CAP_STATUS")
        self.assertEqual(st["words"], 20002)                       # rounded to even
        n = 5 * st["words"]
        data = self.d.capture_read(1, n, chunk=32768)
        self.assertEqual(data, bytes((i * 7 + 101) & 0xff for i in range(n)))

    def test_config_save_and_reboot(self):
        self.run_cli("config", "set", "ip=10.1.2.3", "pmcu_addr=0x32")
        self.run_cli("config", "save")
        self.run_cli("config", "set", "ip=10.9.9.9")               # not saved
        self.d.call("REBOOT")
        out = self.run_cli("config")
        self.assertIn("10.1.2.3", out)
        self.run_cli("config", "set", "pmcu_addr=0x31")
        self.run_cli("config", "save")

    def test_loopback_and_pps(self):
        self.run_cli("txen", "on")
        self.d.call("DELAY", value=505)
        out = self.run_cli("loopback", "--relock")
        self.assertIn("lane 0", out)
        out = self.run_cli("pps")
        self.assertIn("GPSDO 1PPS", out)


UNPROTECTED = 0x600200          # the model's SR1 | SR2 << 8 | SR3 << 16 (hook 0x9F000404): BP 000, QE 1, 25 % drive
PMCU_BIN = os.path.normpath(os.path.join(GW, "..", "firmware", "build", "firmware.bin"))   # the pMCU's own build


def pmcu_image():
    """The pMCU's real firmware image if it is built, else a stand-in with a G0 vector table."""
    if os.path.exists(PMCU_BIN):
        with open(PMCU_BIN, "rb") as f:
            return f.read()
    rnd = random.Random(7)
    return bytes([0x00, 0x90, 0x00, 0x20, 0xCD, 0x68, 0x00, 0x08]) + bytes(rnd.getrandbits(8) for _ in range(40000))


class TestFlashMap(unittest.TestCase):
    """One map: soc.py FLASH (the SoC's FLASH_*_OFFSET constants) and the PC model's hw_flash_offset() agree."""
    def test_soc_and_model_agree(self):
        import ast, re
        src = readtext(os.path.join(GW, "soc.py"))
        node = [n for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FLASH"][0]
        soc = ast.literal_eval(node.value)
        sim = {k: int(v, 16) for k, v in re.findall(r'if \(!strcmp\(w, "(\w+)"\)\) return (0x[0-9A-Fa-f]+);',
                                                   readtext(os.path.join(SIMDIR, "hw_sim.c")))}
        sim["firmware"] = 0x200000                       # hw_flash_offset's fall-through
        self.assertEqual(soc, sim)
        self.assertEqual(soc["golden"], 0xE00000)
        self.assertEqual((soc["golden"] - soc["patterns"]) // 0x10000, 176)
        order = sorted(soc.values())
        self.assertEqual(order, [soc[k] for k in ("bitstream", "firmware", "pmcu", "config", "patterns", "golden",
                                                  "golden_firmware", "golden_pmcu", "jump")])
        self.assertLessEqual(soc["pmcu"] + 0x100 + proto.PMCU_IMAGE_MAX, soc["config"])
        self.assertLessEqual(soc["golden_pmcu"] + 0x100 + proto.PMCU_IMAGE_MAX, soc["jump"])


class TestSafety(unittest.TestCase):
    """The first-bitstream safety items on the simulated device (a sim of its own): the flash map's guard and the
    golden region's block protection, the pMCU reset's hold-off while BOOT_OPT says WAITING, recover.c against the
    ROM bootloader's model (firmware/sim/stm32_bl.c), and the watchdog's kicker and arm state."""
    @classmethod
    def setUpClass(cls):
        cls.sim = SimDevice()
        cls.d = dctx_ecp5.Device("127.0.0.1", cls.sim.port, timeout=1.0)
        # far from the time-seeded seqs of the host tool's own Devices (run_cli): the firmware answers a repeated
        # (seq, cmd) from its reply cache, so a shared Device whose count caught up with the clock would get the
        # tool's last reply instead of acting
        cls.d.seq = 0x10000000

    @classmethod
    def tearDownClass(cls):
        cls.d.sock.close()
        cls.sim.close()

    def run_cli(self, *args):
        f = io.StringIO()
        with redirect_stdout(f):
            dctx_ecp5.main(["-H", "127.0.0.1", "-P", str(self.sim.port)] + list(args))
        return f.getvalue()

    def rd(self, addr):
        return struct.unpack("<I", self.d.call("REG_READ", addr=addr, n=1)["words"])[0]

    def wr(self, addr, v):
        self.d.call("REG_WRITE", addr=addr, value=v, timeout=5.0)

    def flash_op(self, op, off, n):
        self.wr(0x9F000410, off)
        self.wr(0x9F000414, n)
        self.wr(0x9F000418, op)
        return self.rd(0x9F00041C)

    def model_crc(self, n):
        self.wr(0x9F000540, n)
        return self.rd(0x9F000540)

    def tearDown(self):                                  # every test leaves the pMCU powered up afresh and READY
        self.wr(0x9F000500, 0x0006)
        self.wr(0x9F000504, 0)

    # -- the flash ------------------------------------------------------------------------------------------------
    def test_flash_last_slot_cannot_touch_golden(self):
        golden = self.rd(0x9F000400)
        for prot in (True, False):                       # with the block protection, then with it off (JTAG's state)
            if not prot:
                self.wr(0x9F000404, UNPROTECTED)         # SR1 0: unprotected, as --unprotect-flash leaves it
            rnd = random.Random(11)
            bits = [rnd.getrandbits(1) for _ in range(409559)]     # the longest pattern: 51,195 bytes
            r = self.d.load_pattern(0, bits, save_slot=175)
            self.assertEqual(r["verify_errors"], 0)
            self.assertRegex(self.run_cli("pattern", "slots"), r"slot 175: +409559 bits")
            r = self.d.call("PAT_BEGIN", lane=1, save=1, slot=176, nbits=80, p0=0, check=False)
            if r["status"] == 0:                          # the slot is checked at commit
                self.d.call("PAT_DATA", lane=1, offset=0, data=bytes(10))
                r = self.d.call("PAT_COMMIT", lane=1, crc32=binascii.crc32(bytes(10)), check=False, timeout=5.0)
            self.assertEqual(r["status_name"], "BAD_ARG")
            self.assertEqual(self.rd(0x9F000400), golden, "the golden region changed")
        self.assertEqual(self.d.call("FLASH", action=1)["prot_state"], 2)    # protected again
        self.assertEqual(self.d.call("FLASH")["slots"], 176)

    def test_flash_out_of_range_refused(self):
        golden = self.rd(0x9F000400)
        self.wr(0x9F000404, UNPROTECTED)                 # unprotected: the firmware's own guard alone
        bad = (1 << 32) - 1
        cases = [(1, 0xDF0000, 0x10000, 0), (2, 0xDFFF00, 0x100, 0),          # the last pattern block: allowed
                 (1, 0xDF0000, 0x10001, bad), (2, 0xDFFF00, 0x101, bad),       # one byte into the golden region
                 (1, 0xE00000, 1, bad), (2, 0xFFFF00, 0x100, bad), (1, 0xFF0000, 0x10000, bad),
                 (1, 0x1F0000, 0x10000, bad), (2, 0x1FFFFF, 2, bad),           # the bitstream
                 (1, 0x200000, 0, bad), (2, 0xFFFFFFFF, 2, bad), (1, 0x300000, 0xFFFFFFFF, bad),   # empty, wrapping
                 (2, 0x2C0000, 0x100, 0)]
        for op, off, n, want in cases:
            self.assertEqual(self.flash_op(op, off, n), want, f"{'erase' if op == 1 else 'write'} {off:#x}+{n:#x}")
        self.assertEqual(self.rd(0x9F000400), golden)
        self.d.call("FLASH", action=1)

    def test_flash_protection_at_boot_and_left_alone(self):
        r = self.d.call("FLASH")
        self.assertEqual(r["boot_state"], 2, "the model's flash starts unprotected: the boot sets SR1 = 0x10")
        self.d.call("FLASH", action=1)
        w0 = self.rd(0x9F000408)
        for action in (0, 1, 1):                         # read, and set twice: no write when it is right already
            r = self.d.call("FLASH", action=action)
            self.assertEqual((r["prot_state"], r["sr1"] & 0xFC, r["sr2"] & 0x43, r["problems"]), (1, 0x10, 0x02, 0))
        self.assertEqual(self.rd(0x9F000408), w0, "a status-register write although it was right")
        self.assertIn("already set (left alone)", self.run_cli("flash"))
        self.wr(0x9F000404, UNPROTECTED)                 # JTAG unprotected it: one write puts it back
        r = self.d.call("FLASH", action=1)
        self.assertEqual((r["prot_state"], r["sr1"], self.rd(0x9F000408) - w0), (2, 0x10, 1))
        self.wr(0x9F000404, 0x600300)                    # SRL set (and SR1 0): locked until power-off
        r = self.d.call("FLASH", action=1)
        self.assertEqual((r["prot_state"], r["problems"] & 0x08, self.rd(0x9F000408) - w0), (4, 0x08, 1))
        self.wr(0x9F000404, 0x604210)                    # CMP set: inverted; SR2 written with QE kept
        r = self.d.call("FLASH", action=1)
        self.assertEqual((r["prot_state"], r["sr2"] & 0x43, self.rd(0x9F000408) - w0), (2, 0x02, 2))
        self.assertEqual(self.d.call("FLASH", action=1)["prot_state"], 1)

    # -- the pMCU's reset and BOOT_OPT ----------------------------------------------------------------------------
    def test_pod_reset_holds_off_while_waiting(self):
        n0 = self.rd(0x9F000500)
        self.wr(0x9F000500, 0x0017)                      # nBOOT_SEL 1, state WAITING: the option write is coming
        r = self.d.call("PMCU_RESET", check=False, timeout=8.0)
        self.assertEqual(r["status_name"], "BUSY")
        self.assertEqual(self.d.call("RECOVER", action=1, check=False, timeout=8.0)["status_name"], "BUSY")
        self.assertEqual(self.d.call("RECOVER", action=6, source=2, check=False, timeout=8.0)["status_name"], "BUSY")
        self.wr(0x9F000504, 3)                           # and silent: what it said last still holds
        self.assertEqual(self.d.call("PMCU_RESET", check=False, timeout=8.0)["status_name"], "BUSY")
        self.assertEqual(self.d.call("RECOVER", action=1, method=2, check=False, timeout=8.0)["status_name"], "BUSY")
        self.assertEqual((self.rd(0x9F000500) - n0, self.rd(0x9F00050C)), (0, 0))   # no pulse; none while WAITING
        self.wr(0x9F000504, 0)
        self.wr(0x9F000500, 0x0026)                      # DONE: free to reset
        self.assertGreaterEqual(self.d.call("PMCU_RESET", timeout=8.0)["relock_ms"], 100)
        self.assertEqual(self.rd(0x9F000500) - n0, 1)
        self.assertEqual(self.rd(0x9F00060C), 0)         # the block RAMs on the DCU's clock were shut first
        self.assertEqual(self.d.call("MEMCHECK", timeout=10.0)["flags"] >> 3 & 1, 1)      # and are open again

    # -- recover.c against the bootloader's model -----------------------------------------------------------------
    def check_model_clean(self):
        for addr, what in ((0x9F000510, "protocol errors"), (0x9F00051C, "I2C time-outs"), (0x9F000520, "CAL page"),
                           (0x9F00053C, "long clock stretches"), (0x9F00050C, "resets while WAITING"),
                           (0x9F00060C, "the DCU's reference stopped with its block RAMs open")):
            self.assertEqual(self.rd(addr), 0, what)

    def test_recover_flash_staged_image(self):
        img = pmcu_image()
        key0, busy0, pages0 = self.rd(0x9F00052C), self.rd(0x9F000518), self.rd(0x9F000544)
        out = self.run_cli("pmcu-flash", PMCU_BIN if os.path.exists(PMCU_BIN) else self.write_tmp(img))
        self.assertIn(f"staged {len(img)} bytes", out)
        npages = (len(img) + 2047) // 2048
        self.assertIn(f"{npages} pages erased", out)
        self.assertIn("0 differences", out)
        self.assertIn("in: BOOT_KEY", out)               # its firmware answered: the key, no reset
        self.assertIn("out: a PMCU_NRST pulse", out)
        self.assertEqual(self.model_crc(len(img)), binascii.crc32(img))
        self.assertEqual((self.rd(0x9F00052C) - key0, self.rd(0x9F000504)), (1, 0))   # entered once, running again
        self.assertEqual(self.rd(0x9F000544) - pages0, npages)
        self.assertGreater(self.rd(0x9F000518) - busy0, 0, "the no-stretch commands' BUSY was never polled")
        self.assertEqual(self.d.call("DELAY", value=0, enable=3)["enabled"], 1)   # the delay chip driven again
        self.check_model_clean()

    def write_tmp(self, data):
        import tempfile
        f = tempfile.NamedTemporaryFile(delete=False, suffix=".bin")
        f.write(data)
        f.close()
        return f.name

    def test_recover_from_flash_region_and_golden(self):
        img = pmcu_image()[:30000]
        r = dctx_ecp5.pmcu_stage(self.d, img, save=True)
        self.assertEqual((r["flash_size"], r["flash_crc"]), (len(img), binascii.crc32(img)))
        blob = dctx_ecp5.pmcu_region_blob(img)           # the same layout as `pmcu-image pack` writes for JTAG
        self.assertEqual(r["golden_size"], 6000)         # the model's golden copy
        self.assertEqual(blob[:16], struct.pack("<IIII", 0x4D504344, len(img), binascii.crc32(img), 0))
        self.assertEqual((len(blob), blob[0x100:]), (0x100 + len(img), img))
        self.d.call("PMCU_IMAGE", action=1, size=100)    # the staged image replaced: the flash copy is the source
        r = self.d.call("RECOVER", action=6, source=1, timeout=60.0)
        self.assertEqual((r["errors"], r["pages"]), (0, 15))
        self.assertEqual(self.model_crc(len(img)), binascii.crc32(img))
        r = self.d.call("RECOVER", action=6, source=2, timeout=60.0)
        g = self.d.call("PMCU_IMAGE")
        self.assertEqual((r["errors"], r["pages"], self.model_crc(6000)), (0, 3, g["golden_crc"]))
        self.check_model_clean()

    def test_recover_blank_pmcu(self):
        """A blank pMCU starts its bootloader by itself; after flashing, its empty-check flag (latched at power-up)
        sends a reset back to the ROM, so the firmware uses Go."""
        self.wr(0x9F000508, 1)
        out = self.run_cli("pmcu-boot", "probe")
        self.assertIn("answering: the ROM bootloader (0x51); bootloader protocol 1.2, 18 commands, PID 0x460", out)
        r = self.d.call("RECOVER", action=6, source=2, timeout=60.0)
        self.assertEqual((r["method"] & 15, r["method"] >> 4, r["errors"]), (0, 5, 0))
        self.assertEqual(self.rd(0x9F000504), 0)
        self.assertTrue(r["state"] & 2)
        g0 = self.rd(0x9F000548)                          # until a power cycle every reset starts the ROM again:
        self.d.call("PMCU_RESET", timeout=8.0)            # PMCU_RESET sends Go
        self.assertEqual((self.rd(0x9F000548) - g0, self.rd(0x9F000504)), (1, 0))
        self.check_model_clean()

    def test_recover_pin_path(self):
        """A pMCU whose firmware hangs: the pin.  BOOT0 high, PMCU_NRST low 1 ms or more, BOOT0 held 10 ms after."""
        self.wr(0x9F000504, 3)
        pins0 = self.rd(0x9F000538)
        out = self.run_cli("pmcu-boot", "enter")
        self.assertIn("entered: the pin", out)
        self.assertEqual(self.rd(0x9F000538) - pins0, 1)
        self.assertGreaterEqual(self.rd(0x9F000528), 1000)
        self.assertGreaterEqual(self.rd(0x9F000524), 10000)
        r = self.d.call("RECOVER", action=3, addr=0x08000000, n=16)
        self.assertEqual(len(r["data"]), 16)
        self.assertEqual(self.d.call("DELAY", value=0, enable=3)["enabled"], 0)   # undriven while its PLL is off
        self.assertIn("left: a PMCU_NRST pulse", self.run_cli("pmcu-boot", "exit"))
        self.assertEqual(self.rd(0x9F000504), 0)
        self.assertEqual(self.d.call("DELAY", value=0, enable=3)["enabled"], 1)
        self.check_model_clean()

    def test_recover_refusals(self):
        """No mass erase or CAL page, double-word alignment, no image that does not start like a G0's."""
        self.d.call("RECOVER", action=1, timeout=8.0)
        for kw in (dict(action=5, addr=63, n=1), dict(action=5, addr=60, n=4), dict(action=5, addr=0, n=64),
                   dict(action=5, addr=0xFFFFFFFF, n=2),
                   dict(action=4, addr=0x08000004, data=bytes(8)), dict(action=4, addr=0x08000000, data=bytes(12))):
            self.assertEqual(self.d.call("RECOVER", check=False, **kw)["status_name"], "BAD_ARG", str(kw))
        self.d.call("RECOVER", action=2, timeout=8.0)
        e0 = self.rd(0x9F000544)
        dctx_ecp5.pmcu_stage(self.d, bytes(range(256)) * 8)
        self.assertEqual(self.d.call("RECOVER", action=6, source=0, check=False, timeout=8.0)["status_name"], "BAD_ARG")
        self.assertEqual(self.rd(0x9F000544), e0, "a page was erased for an image that was refused")
        self.check_model_clean()

    def test_recover_resync_on_another_get_length(self):
        """Get read with the wrong guess (a V1.1 bootloader lists 17 commands): resync and read again."""
        self.wr(0x9F00050C, 0x11)
        try:
            o0 = self.rd(0x9F000530)
            self.d.call("RECOVER", action=1, timeout=8.0)
            r = self.d.call("RECOVER", action=0, timeout=8.0)
            self.assertEqual((r["bl_version"], r["ncmds"], r["pid"]), (0x11, 17, 0x460))
            self.assertGreaterEqual(self.rd(0x9F000530) - o0, 1)     # the guess, longer than its answer
            self.d.call("RECOVER", action=2, timeout=8.0)
        finally:
            self.wr(0x9F00050C, 0x12)
        self.check_model_clean()

    # -- the block RAMs on the DCU's clock (README section 20) -------------------------------------------------------
    def hurt(self, where, word, bits):
        self.wr(0x9F000604, where << 16 | word)
        self.wr(0x9F000600, bits)

    def test_memcheck_finds_and_repairs(self):
        rnd = random.Random(5)
        for ln, n in ((0, 6000), (1, 12345)):
            fn = self.write_tmp("".join(rnd.choice("01") for _ in range(n)).encode())
            try:
                self.run_cli("pattern", "load", fn, "-l", str(ln))
            finally:
                os.unlink(fn)
        out = self.run_cli("memcheck")
        self.assertEqual(out.count("right"), 3, out)
        self.hurt(2, 0, 1); self.hurt(2, 700, 1 << 27)           # one bit of a cosine, one of a sine
        self.hurt(0, 151, 1 << 9); self.hurt(1, 0, 3)            # the last word of lane 0 (k + 1), the first of lane 1
        self.wr(0x9F000608, 1)
        with self.assertRaises(SystemExit):
            self.run_cli("memcheck")
        r = self.d.call("MEMCHECK", timeout=10.0)                 # looking changes nothing
        self.assertEqual((r["flags"], r["table_bad"], r["first"], r["pat0_bad"], r["pat1_bad"], r["left"]), (0x1F, 2, 0, 1, 1, 4))
        self.assertIn("READ ON A BAD CLOCK", self.run_cli("info"))
        out = self.run_cli("memcheck", "--repair")
        self.assertIn("2 WRONG, the first at 0", out)
        self.assertIn("all right", out)
        r = self.d.call("MEMCHECK", timeout=10.0)
        self.assertEqual((r["flags"], r["table_bad"], r["first"], r["left"]), (0x0F, 0, 0xFFFF, 0))

    # -- the watchdog ---------------------------------------------------------------------------------------------
    def test_wdt_kicker_and_arm(self):
        self.wr(0x9F000420, 1)                           # the FPGA reloads: the grace
        k = self.d.call("WDT")["kicker"]
        self.assertEqual(k & 0xE, 0x6)                   # toggling, in the grace (no kick yet)
        l0 = k >> 16
        self.wr(0x9F000100, 1_000_000)                   # 1 s of main loop
        k = self.d.call("WDT")["kicker"]
        self.assertEqual(k & 0xE, 0x2)                   # toggling on leases
        self.assertTrue(9 <= (k >> 16) - l0 <= 12, (k >> 16) - l0)   # every 100 ms
        out = self.run_cli("wdt", "arm", "--save")
        self.assertIn("CONTROL[13] ARMED", out)
        self.assertIn("WDT_EN driven high", out)
        self.assertIn("CAL_WDT_ARM 0x0001 (armed at power-up)", out)
        self.d.call("PMCU_RESET", timeout=8.0)           # the stored flag arms it again at start
        r = self.d.call("WDT")
        self.assertEqual((r["pmcu_control"] & 0x2000, r["boot_opt"] & 0x2000, r["cal_wdt_arm"]), (0x2000, 0x2000, 1))
        self.run_cli("wdt", "disarm")                    # now, not stored
        r = self.d.call("WDT")
        self.assertEqual((r["pmcu_control"] & 0x2000, r["cal_wdt_arm"]), (0, 1))
        self.run_cli("wdt", "disarm", "--save")
        self.d.call("PMCU_RESET", timeout=8.0)
        r = self.d.call("WDT")
        self.assertEqual((r["pmcu_control"] & 0x2000, r["cal_wdt_arm"]), (0, 0))
        self.assertEqual(self.d.call("WDT", action=0, save=1, check=False)["status_name"], "BAD_ARG")
        self.assertIn("STOPPED", self.run_cli("wdt", "stop"))
        self.wr(0x9F000100, 3_000_000)                   # the main loop still kicks: nothing restarts it
        self.assertEqual(self.d.call("WDT")["kicker"] & 0xA, 0x8)
        self.wr(0x9F000420, 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
