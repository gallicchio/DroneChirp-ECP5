#!/usr/bin/env python3
"""isolation_analysis.py - the drone's transmit-to-GNSS-antenna isolation, and what it does to the ZED-F9Ps.

docs/gnss_timing/ISOLATION_MEASUREMENT.md.  This turns that plan's logs and instrument files into:
  - the isolation in dB from the transmit jack to each GNSS antenna element (FRONTEND.md 3.1's definition), per
    GNSS group and against frequency;
  - the C/N0 loss per group against the transmit PSD, and the PSD at the jack that costs 1 dB;
  - the active antenna's LNA gain (method B) and the isolation from a VNA S21;
  - the decision table: which band plan and notch options pass at the measured isolation.
Starter code: nothing here has met real data yet.  `selftest` runs synthetic data through every analysis path.

Subcommands
  log       configure one ZED-F9P over USB (RAM layer only; UART1/UART2 untouched) and record its UBX stream with a
            host-time index.  Needs pyserial.
  ulg2ubx   pull the raw UBX streams out of a PX4 .ulg's gps_dump topic (GPS_DUMP_COMM=1).  Needs pyulog.
  cal       method A, step A3: MON-SPAN's scale (dB per count, offset, bin convention) from a conducted tone at the
            F9P's antenna port
  cn0       method A: C/N0 loss per group (NAV-SIG) for every ON step against its adjacent OFF steps; fits the
            isolation
  span      method A: MON-SPAN rise over the floor per bin during each ON step; I/N and isolation against frequency;
            CW tone levels
  rf        MON-RF per RF block (AGC, noise per ms, CW suppression, jamming state, antenna status) per step
  gain      method B: the active antenna's LNA gain from spectrum-analyzer noise floors (absorber; Y-factor with sky)
  vna       method B: isolation = G - S21(dB) from a VNA file and the gain; optional time gate
  decide    the decision table for measured isolations (bands B/C/D, the pod's options, the RFSoC DAC)
  figure    docs/images/gnss_timing/isolation_decision.png
  selftest  synthetic data through cal, cn0, span, rf, gain and vna; checks the injected numbers come back

Inputs
  *.ubx       the receiver's raw stream (u-center and RTKLIB read it).  `log` also writes <file>.idx.csv
              (host_unix_s, offset, cls, id): each frame's host time.  Without it, MON-* messages take the time of
              the NAV-PVT before them.
  schedule    CSV, one row per step (ON and OFF alternating; see the plan, section 7):
                utc_start, utc_stop   unix seconds or ISO 8601 UTC ("2027-03-14T15:02:11Z")
                state                 on | off
                waveform              free text (cw, l2comb, chirpC, ...)
                f_lo_mhz, f_hi_mhz    the occupied band of a flat waveform; for a CW tone, f_lo_mhz = the tone
                psd_jack_dbm_hz       transmit PSD at the jack (the transmit cable's antenna end), flat over the band
                tone_dbm              a CW tone's power at the jack (for `cal`: at the F9P's antenna port)
                psd_l1, psd_l2, psd_l5   optional: the PSD at the jack in that group (a notched chirp), overriding
                note
  SA CSV      frequency (Hz) and level (dBm in the RBW, or dBm/Hz with --units dbm_hz); lines that do not start
              with a number are skipped
  VNA         Touchstone .s2p (Hz/kHz/MHz/GHz; MA, DB or RI) or CSV (frequency Hz, S21 dB)

Conventions
  N0 = -171.5 dBm/Hz at the antenna element (FRONTEND.md 2.2: system NF 2.5 dB); --n0 changes it.  The C/N0 method
  measures I/N directly, so the decision does not depend on N0: N0 only converts I/N into "isolation".
  C/N0 loss = 10 log10(1 + I/N); 1 dB of loss is I/N = -5.87 dB.
  Outputs go to build/gnss_timing/isolation/ unless --out is given.

Usage examples
  python3 sim/gnss_timing/isolation_analysis.py log --port /dev/ttyACM0 --out ~/iso/f9p_front --rawx
  python3 sim/gnss_timing/isolation_analysis.py cn0  --ubx front.ubx --schedule steps.csv --plot
  python3 sim/gnss_timing/isolation_analysis.py span --ubx front.ubx --schedule steps.csv --cal span_cal.json
  python3 sim/gnss_timing/isolation_analysis.py gain --hot absorber.csv --cold sky.csv --rbw-hz 1e6 --t-hot 295
  python3 sim/gnss_timing/isolation_analysis.py vna  --s21 tx_to_front.s2p --gain-json gain.json --gate-ns 0,8
  python3 sim/gnss_timing/isolation_analysis.py decide --iso-l2 48 --iso-l1 52 --iso-l5 47
  python3 sim/gnss_timing/isolation_analysis.py figure
  python3 sim/gnss_timing/isolation_analysis.py selftest
"""
import argparse
import calendar
import csv
import json
import math
import os
import struct
import sys
import tempfile
import time
from datetime import datetime, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_DEFAULT = os.path.join(ROOT, "build", "gnss_timing", "isolation")
BUDGET_JSON = os.path.join(ROOT, "build", "gnss_timing", "budget.json")
FIG = os.path.join(ROOT, "docs", "images", "gnss_timing", "isolation_decision.png")

N0_DEFAULT = -171.5                  # dBm/Hz at the antenna element (FRONTEND.md 2.2)
IN_1DB = 10 * math.log10(10 ** 0.1 - 1)   # I/N for 1 dB of C/N0 loss: -5.87 dB
KT_DBM_HZ_1K = 10 * math.log10(1.380649e-23 * 1e3)   # -198.6 dBm/Hz at 1 K

# GNSS groups (MHz).  L2 is the ZED-F9P's second band (GPS L2C, GLONASS G2, Galileo E5b, BeiDou B2I).
GROUPS = {"L1": (1559.0, 1610.0), "L2": (1197.0, 1257.0), "L5": (1164.0, 1191.0), "E6": (1258.0, 1300.0)}
# UBX (gnssId, sigId) -> group (interface description HPG 1.32, table 4)
SIG_GROUP = {(0, 0): "L1", (0, 3): "L2", (0, 4): "L2", (0, 6): "L5", (0, 7): "L5",
             (1, 0): "L1",
             (2, 0): "L1", (2, 1): "L1", (2, 3): "L5", (2, 4): "L5", (2, 5): "L2", (2, 6): "L2",
             (3, 0): "L1", (3, 1): "L1", (3, 2): "L2", (3, 3): "L2", (3, 5): "L1", (3, 7): "L5",
             (5, 0): "L1", (5, 1): "L1", (5, 4): "L2", (5, 5): "L2", (5, 8): "L5", (5, 9): "L5",
             (6, 0): "L1", (6, 2): "L2", (7, 0): "L5"}
GNSS_NAME = {0: "GPS", 1: "SBAS", 2: "GAL", 3: "BDS", 5: "QZSS", 6: "GLO", 7: "NavIC"}

# CFG-MSGOUT keys for the USB port (HPG 1.32 interface description, section 6.9.13), all U1 rates
MSGOUT_USB = {"MON_SPAN": 0x2091038E, "MON_RF": 0x2091035C, "NAV_SIG": 0x20910348, "NAV_SAT": 0x20910018,
              "NAV_PVT": 0x20910009, "NAV_RELPOSNED": 0x20910090, "RXM_RAWX": 0x209102A7,
              "RXM_SFRBX": 0x20910234, "MON_SYS": 0x209106A0}
CFG_ITFM_ENABLE = 0x1041000D        # L: interference (jamming) monitor, needed for MON-RF jammingState


# ----------------------------------------------------------------------------------------------------------------
# UBX framing and the few messages this needs
# ----------------------------------------------------------------------------------------------------------------
def ubx_checksum(body):
    arr = np.frombuffer(bytes(body), dtype=np.uint8).astype(np.int64)
    ck_a = int(arr.sum()) & 0xFF
    ck_b = int((np.arange(len(arr), 0, -1) * arr).sum()) & 0xFF
    return ck_a, ck_b


def ubx_frame(cls, mid, payload):
    body = bytes([cls, mid]) + struct.pack("<H", len(payload)) + bytes(payload)
    a, b = ubx_checksum(body)
    return b"\xb5\x62" + body + bytes([a, b])


def ubx_frames(data):
    """Yield (offset, cls, id, payload) for each UBX frame with a good checksum; NMEA and RTCM bytes are skipped."""
    i, n = 0, len(data)
    while True:
        i = data.find(b"\xb5\x62", i)
        if i < 0 or i + 8 > n:
            return
        length = data[i + 4] | (data[i + 5] << 8)
        end = i + 8 + length
        if end > n:
            return
        a, b = ubx_checksum(data[i + 2:i + 6 + length])
        if a == data[end - 2] and b == data[end - 1]:
            yield i, data[i + 2], data[i + 3], data[i + 6:i + 6 + length]
            i = end
        else:
            i += 2


def valset_payload(keys, layers=0x01):
    """CFG-VALSET (0x06 0x8a), version 0, RAM layer by default.  keys: [(key_id, value)]."""
    out = bytearray([0x00, layers, 0x00, 0x00])
    for key, val in keys:
        size = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8}[(key >> 28) & 0x7]
        out += struct.pack("<I", key) + int(val).to_bytes(size, "little")
    return bytes(out)


def decode_nav_pvt(p):
    itow, year, month, day, hour, minute, sec, valid = struct.unpack_from("<IHBBBBBB", p, 0)
    nano, = struct.unpack_from("<i", p, 16)
    fix_type, flags, _, num_sv = struct.unpack_from("<BBBB", p, 20)
    t = None
    if valid & 0x03 == 0x03 and year > 2000:
        t = calendar.timegm((year, month, day, hour, minute, sec)) + nano * 1e-9
    return {"itow": itow, "t": t, "fix": fix_type, "carr": (flags >> 6) & 3, "nsv": num_sv}


def decode_nav_sig(p):
    itow, _ver, nsig = struct.unpack_from("<IBB", p, 0)
    sigs = []
    for k in range(nsig):
        g, sv, sid, fid, _pr, cno, q = struct.unpack_from("<BBBBhBB", p, 8 + 16 * k)
        sigs.append((g, sv, sid, fid, cno, q))
    return itow, sigs


def decode_mon_span(p):
    nblk = p[1]
    blocks = []
    for k in range(nblk):
        o = 4 + 272 * k
        spec = np.frombuffer(p[o:o + 256], dtype=np.uint8).astype(float)
        span, res, center = struct.unpack_from("<III", p, o + 256)
        blocks.append({"spec": spec, "span": span, "res": res, "center": center, "pga": p[o + 268]})
    return blocks


def decode_mon_rf(p):
    nblk = p[1]
    out = []
    for k in range(nblk):
        o = 4 + 24 * k
        bid, flags, ant_st, ant_pw = struct.unpack_from("<BBBB", p, o)
        noise, agc = struct.unpack_from("<HH", p, o + 12)
        cw = p[o + 16]
        out.append({"block": bid, "jam": flags & 3, "ant_status": ant_st, "ant_power": ant_pw,
                    "noise": noise, "agc": agc, "cw": cw})
    return out


def decode_relposned(p):
    itow, = struct.unpack_from("<I", p, 4)
    flags, = struct.unpack_from("<I", p, 60) if len(p) >= 64 else (0,)
    return {"itow": itow, "carr": (flags >> 3) & 3, "heading_ok": (flags >> 8) & 1}


def read_ubx(path, time_offset_s=0.0):
    """Parse a .ubx file.  Returns a dict of time-stamped records."""
    data = open(path, "rb").read()
    idx = {}
    idx_path = path + ".idx.csv"
    if os.path.exists(idx_path):
        with open(idx_path) as f:
            for row in csv.DictReader(f):
                idx[int(row["offset"])] = float(row["host_unix_s"])
    pvt_time = {}
    last_t = None
    out = {"sig": [], "span": [], "rf": [], "pvt": [], "rel": [], "ver": None}
    for off, cls, mid, p in ubx_frames(data):
        host_t = idx.get(off)
        if (cls, mid) == (0x01, 0x07) and len(p) >= 92:
            d = decode_nav_pvt(p)
            if d["t"] is not None:
                pvt_time[d["itow"]] = d["t"]
                last_t = d["t"]
            d["t"] = host_t if host_t is not None else d["t"]
            out["pvt"].append(d)
        elif (cls, mid) == (0x01, 0x43):
            itow, sigs = decode_nav_sig(p)
            t = host_t if host_t is not None else pvt_time.get(itow, last_t)
            if t is not None:
                out["sig"].append((t, sigs))
        elif (cls, mid) == (0x0A, 0x31):
            t = host_t if host_t is not None else last_t
            if t is not None:
                out["span"].append((t, decode_mon_span(p)))
        elif (cls, mid) == (0x0A, 0x38):
            t = host_t if host_t is not None else last_t
            if t is not None:
                out["rf"].append((t, decode_mon_rf(p)))
        elif (cls, mid) == (0x01, 0x3C) and len(p) >= 64:
            d = decode_relposned(p)
            d["t"] = host_t if host_t is not None else pvt_time.get(d["itow"], last_t)
            out["rel"].append(d)
        elif (cls, mid) == (0x0A, 0x04) and len(p) >= 40:
            out["ver"] = {"sw": p[0:30].split(b"\0")[0].decode(errors="replace"),
                          "hw": p[30:40].split(b"\0")[0].decode(errors="replace"),
                          "ext": [p[40 + 30 * k:70 + 30 * k].split(b"\0")[0].decode(errors="replace")
                                  for k in range((len(p) - 40) // 30)]}
    if time_offset_s:
        out["sig"] = [(t + time_offset_s, s) for t, s in out["sig"]]
        out["span"] = [(t + time_offset_s, s) for t, s in out["span"]]
        out["rf"] = [(t + time_offset_s, s) for t, s in out["rf"]]
    return out


# ----------------------------------------------------------------------------------------------------------------
# The step schedule
# ----------------------------------------------------------------------------------------------------------------
def parse_time(s):
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()


def fnum(row, key):
    v = (row.get(key) or "").strip()
    return float(v) if v else None


def read_schedule(path):
    steps = []
    with open(path) as f:
        for row in csv.DictReader(f):
            if not (row.get("utc_start") or "").strip():
                continue
            s = {"t0": parse_time(row["utc_start"]), "t1": parse_time(row["utc_stop"]),
                 "on": row.get("state", "").strip().lower() == "on",
                 "waveform": (row.get("waveform") or "").strip(), "note": (row.get("note") or "").strip(),
                 "f_lo": fnum(row, "f_lo_mhz"), "f_hi": fnum(row, "f_hi_mhz"),
                 "psd": fnum(row, "psd_jack_dbm_hz"), "tone": fnum(row, "tone_dbm"),
                 "psd_group": {g: fnum(row, "psd_" + g.lower()) for g in GROUPS}}
            steps.append(s)
    steps.sort(key=lambda s: s["t0"])
    for k, s in enumerate(steps):
        s["k"] = k
    return steps


def step_psd(step, group):
    """The transmit PSD at the jack in a GNSS group for this step (dBm/Hz), or None."""
    if step["psd_group"].get(group) is not None:
        return step["psd_group"][group]
    if step["psd"] is None or step["f_lo"] is None or step["f_hi"] is None:
        return None
    lo, hi = GROUPS[group]
    overlap = min(hi, step["f_hi"]) - max(lo, step["f_lo"])
    return step["psd"] if overlap >= 0.5 * (hi - lo) else None


def psd_at(step, f_mhz):
    """The transmit PSD at the jack against frequency for a flat waveform; NaN outside its band."""
    out = np.full(np.shape(f_mhz), np.nan)
    for g, (lo, hi) in GROUPS.items():
        if step["psd_group"].get(g) is not None:
            out[(f_mhz >= lo) & (f_mhz <= hi)] = step["psd_group"][g]
    if step["psd"] is not None and step["f_lo"] is not None and step["f_hi"] is not None:
        m = (f_mhz >= step["f_lo"]) & (f_mhz <= step["f_hi"]) & np.isnan(out)
        out[m] = step["psd"]
    return out


def neighbours_off(steps, k):
    """The OFF steps immediately before and after ON step k."""
    before = [s for s in steps[:k] if not s["on"]][-1:]
    after = [s for s in steps[k + 1:] if not s["on"]][:1]
    return before + after


# ----------------------------------------------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------------------------------------------
def db(x):
    return 10 * np.log10(x)


def undb(x):
    return 10 ** (np.asarray(x) / 10)


def loss_model(psd, p1):
    """C/N0 loss (dB) at transmit PSD psd when I = N at p1 (both dBm/Hz at the jack)."""
    return db(1 + undb(np.asarray(psd) - p1))


def fit_p1(psd, loss, sigma=None):
    """Least-squares P1 for loss = 10 log(1 + 10^((P - P1)/10)), by grid search."""
    psd, loss = np.asarray(psd, float), np.asarray(loss, float)
    w = 1 / np.maximum(np.asarray(sigma, float), 0.05) ** 2 if sigma is not None else np.ones_like(loss)
    grid = np.arange(psd.min() - 40, psd.max() + 40, 0.02)
    cost = [(w * (loss_model(psd, g) - loss) ** 2).sum() for g in grid]
    p1 = float(grid[int(np.argmin(cost))])
    resid = loss - loss_model(psd, p1)
    return p1, float(np.sqrt(np.mean(resid ** 2)))


def out_dir(a):
    d = os.path.expanduser(a.out or OUT_DEFAULT)
    os.makedirs(d, exist_ok=True)
    return d


def write_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, default=lambda o: float(o) if isinstance(o, np.floating) else str(o))
    print("wrote", path)


def md_table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(lines)


def f1(x, nd=1):
    return "-" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{nd}f}"


# ----------------------------------------------------------------------------------------------------------------
# log: configure one F9P (RAM layer, USB only) and record
# ----------------------------------------------------------------------------------------------------------------
def cmd_log(a):
    import serial                                     # pyserial
    keys = [(MSGOUT_USB[m], a.rate) for m in ("MON_SPAN", "MON_RF", "NAV_SIG", "NAV_SAT", "NAV_PVT",
                                               "NAV_RELPOSNED", "MON_SYS")]
    if a.rawx:
        keys += [(MSGOUT_USB["RXM_RAWX"], a.rate), (MSGOUT_USB["RXM_SFRBX"], 1)]
    if a.itfm:
        keys += [(CFG_ITFM_ENABLE, 1)]
    base = os.path.expanduser(a.out)
    os.makedirs(os.path.dirname(base) or ".", exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = f"{base}_{stamp}.ubx"
    ser = serial.Serial(a.port, 460800, timeout=0.2)
    ser.reset_input_buffer()
    ser.write(ubx_frame(0x06, 0x8A, valset_payload(keys)))       # CFG-VALSET, RAM only
    ack, buf, t_end = None, b"", time.time() + 3
    while ack is None and time.time() < t_end:
        buf += ser.read(4096)
        for _, cls, mid, p in ubx_frames(buf):
            if cls == 0x05 and len(p) >= 2 and p[0] == 0x06 and p[1] == 0x8A:
                ack = (mid == 0x01)
    print("CFG-VALSET (RAM, USB):", {True: "ACK", False: "NAK", None: "no reply"}[ack])
    if not ack:
        print("  a NAK means a key this firmware lacks; try without --itfm, or check MON-VER")
    ser.write(ubx_frame(0x0A, 0x04, b""))                         # poll MON-VER into the log
    n_bytes, n_frames, t_stop = 0, 0, (time.time() + a.duration) if a.duration else None
    pend, pend_off = b"", 0
    print(f"recording {a.port} -> {path} (Ctrl-C to stop)")
    with open(path, "wb") as fu, open(path + ".idx.csv", "w") as fi:
        fi.write("host_unix_s,offset,cls,id\n")
        try:
            while t_stop is None or time.time() < t_stop:
                chunk = ser.read(8192)
                if not chunk:
                    continue
                now = time.time()
                fu.write(chunk)
                pend += chunk
                last_end = 0
                for off, cls, mid, p in ubx_frames(pend):
                    fi.write(f"{now:.3f},{pend_off + off},{cls},{mid}\n")
                    last_end = off + 8 + len(p)
                    n_frames += 1
                keep = max(last_end, len(pend) - 70000)         # keep a possibly partial frame
                pend_off += keep
                pend = pend[keep:]
                n_bytes += len(chunk)
        except KeyboardInterrupt:
            pass
    print(f"{n_bytes} bytes, {n_frames} UBX frames")


# ----------------------------------------------------------------------------------------------------------------
# ulg2ubx: PX4 gps_dump -> .ubx
# ----------------------------------------------------------------------------------------------------------------
def cmd_ulg2ubx(a):
    from pyulog import ULog
    u = ULog(a.ulg, message_name_filter_list=["gps_dump"])
    dumps = [d for d in u.data_list if d.name == "gps_dump"]
    if not dumps:
        sys.exit("no gps_dump topic: set GPS_DUMP_COMM=1 before the flight")
    d = dumps[0]
    keys = sorted([k for k in d.data if k.startswith("data[")], key=lambda s: int(s[5:-1]))
    arr = np.stack([d.data[k] for k in keys], axis=1).astype(np.uint8)
    inst = d.data.get("instance", np.zeros(len(arr), int))
    lens = d.data["len"].astype(int)
    for which in sorted(set(inst.tolist())):
        sel = (inst == which) & ((lens & 0x80) == 0)            # bit 7 set = sent to the receiver
        buf = b"".join(bytes(arr[i, :lens[i] & 0x7F]) for i in np.nonzero(sel)[0])
        path = os.path.join(out_dir(a), os.path.basename(a.ulg).replace(".ulg", f"_gps{which}.ubx"))
        open(path, "wb").write(buf)
        print(f"instance {which}: {len(buf)} bytes -> {path}")


# ----------------------------------------------------------------------------------------------------------------
# cn0: C/N0 loss per group against the transmit PSD
# ----------------------------------------------------------------------------------------------------------------
def step_means_cno(sig, step, settle):
    """Per signal key: mean C/N0 over the step, from signals with code lock (qualityInd >= 4)."""
    acc = {}
    for t, sigs in sig:
        if step["t0"] + settle <= t < step["t1"]:
            for g, sv, sid, fid, cno, q in sigs:
                if cno > 0 and q >= 4 and (g, sid) in SIG_GROUP:
                    acc.setdefault((g, sv, sid), []).append(cno)
    return {k: (float(np.mean(v)), len(v)) for k, v in acc.items()}


def analyse_cn0(rec, steps, settle=5.0, n0=N0_DEFAULT):
    rows = []
    for s in steps:
        if not s["on"]:
            continue
        offs = neighbours_off(steps, s["k"])
        if not offs:
            continue
        on = step_means_cno(rec["sig"], s, settle)
        off_maps = [step_means_cno(rec["sig"], o, settle) for o in offs]
        for grp in GROUPS:
            deltas, lost = [], 0
            keys = set().union(*[m.keys() for m in off_maps])
            for key in keys:
                if SIG_GROUP[(key[0], key[2])] != grp:
                    continue
                ref = [m[key][0] for m in off_maps if key in m]
                if key in on:
                    deltas.append(np.mean(ref) - on[key][0])
                elif all(key in m for m in off_maps):
                    lost += 1
            if not deltas and not lost:
                continue
            d = np.array(deltas) if deltas else np.array([np.nan])
            med = float(np.nanmedian(d))
            mad = float(np.nanmedian(np.abs(d - med))) * 1.4826 if deltas else np.nan
            sig_med = mad / math.sqrt(max(len(deltas), 1)) * 1.25 if deltas else np.nan
            psd = step_psd(s, grp)
            iso1 = None
            if psd is not None and 0.2 < med < 25:
                iso1 = psd - n0 - db(undb(med) - 1)
            rows.append({"step": s["k"], "waveform": s["waveform"], "group": grp, "psd_jack": psd,
                         "loss_db": med, "sigma_db": sig_med, "n_sig": len(deltas), "n_lost": lost,
                         "iso_single_db": iso1, "t0": s["t0"]})
    fits = {}
    for grp in GROUPS:
        r = [x for x in rows if x["group"] == grp and x["psd_jack"] is not None and 0.1 < x["loss_db"] < 20
             and x["n_lost"] <= 0.3 * max(x["n_sig"], 1)]
        if len(r) >= 2:
            p1, rms = fit_p1([x["psd_jack"] for x in r], [x["loss_db"] for x in r], [x["sigma_db"] for x in r])
            fits[grp] = {"p1_dbm_hz": p1, "iso_db": p1 - n0, "psd_1db_dbm_hz": p1 + IN_1DB,
                         "n_steps": len(r), "rms_db": rms}
    return rows, fits


def cmd_cn0(a):
    rec = read_ubx(a.ubx, a.time_offset)
    steps = read_schedule(a.schedule)
    rows, fits = analyse_cn0(rec, steps, a.settle, a.n0)
    d = out_dir(a)
    tag = os.path.splitext(os.path.basename(a.ubx))[0]
    md = [f"# C/N0 loss: {os.path.basename(a.ubx)}", "", f"Receiver: {rec['ver']}", "",
          md_table(["step", "waveform", "group", "PSD at jack dBm/Hz", "C/N0 loss dB", "+-", "signals",
                    "lost", "isolation from this step dB"],
                   [[r["step"], r["waveform"], r["group"], f1(r["psd_jack"]), f1(r["loss_db"], 2),
                     f1(r["sigma_db"], 2), r["n_sig"], r["n_lost"], f1(r["iso_single_db"])] for r in rows]),
          "", f"Fit (N0 = {a.n0} dBm/Hz at the element):", "",
          md_table(["group", "steps", "PSD for I = N, dBm/Hz", "PSD for 1 dB loss", "isolation dB", "rms dB"],
                   [[g, v["n_steps"], f1(v["p1_dbm_hz"]), f1(v["psd_1db_dbm_hz"]), f1(v["iso_db"]),
                     f1(v["rms_db"], 2)] for g, v in fits.items()])]
    print("\n".join(md))
    open(os.path.join(d, tag + "_cn0.md"), "w").write("\n".join(md) + "\n")
    write_json(os.path.join(d, tag + "_cn0.json"), {"rows": rows, "fits": fits, "n0": a.n0, "ver": rec["ver"]})
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6.5, 4))
        for grp, col in zip(GROUPS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]):
            r = [x for x in rows if x["group"] == grp and x["psd_jack"] is not None]
            if not r:
                continue
            ax.errorbar([x["psd_jack"] for x in r], [x["loss_db"] for x in r],
                        yerr=[x["sigma_db"] for x in r], fmt="o", ms=5, color=col, label=grp)
            if grp in fits:
                p = np.linspace(min(x["psd_jack"] for x in r) - 5, max(x["psd_jack"] for x in r) + 5, 200)
                ax.plot(p, loss_model(p, fits[grp]["p1_dbm_hz"]), color=col, lw=1.5)
        ax.axhline(1.0, color="#898781", lw=1, ls="--")
        ax.set_xlabel("transmit PSD at the jack in the group (dBm/Hz)")
        ax.set_ylabel("C/N0 loss (dB)")
        ax.grid(color="#e1e0d9", lw=0.6)
        ax.legend(frameon=False)
        fig.tight_layout()
        fig.savefig(os.path.join(d, tag + "_cn0.png"), dpi=150)
        print("wrote", os.path.join(d, tag + "_cn0.png"))


# ----------------------------------------------------------------------------------------------------------------
# MON-SPAN: levels, calibration, rise over floor
# ----------------------------------------------------------------------------------------------------------------
def span_freqs(blk, bin_ref=128):
    """Bin centres in MHz: f(i) = center + span (i - bin_ref) / 256.  The integration manual (R16) says 128, the
    interface description (HPG 1.32) says 127; `cal` measures which."""
    i = np.arange(256)
    return (blk["center"] + blk["span"] * (i - bin_ref) / 256.0) / 1e6


def span_level(blk, db_per_count=0.25):
    """Input-referred relative level (dB): counts x 0.25 dB minus the PGA gain (integration manual 3.18)."""
    return blk["spec"] * db_per_count - blk["pga"]


def span_step_mean(span, step, settle, db_per_count=0.25):
    """Per RF block: (centre MHz, freqs, mean level in dB averaged in power, n spectra)."""
    acc = {}
    for t, blocks in span:
        if step["t0"] + settle <= t < step["t1"]:
            for b, blk in enumerate(blocks):
                acc.setdefault(b, {"blk": blk, "lin": []})["lin"].append(undb(span_level(blk, db_per_count)))
    out = {}
    for b, v in acc.items():
        out[b] = (v["blk"], db(np.mean(v["lin"], axis=0)), len(v["lin"]))
    return out


def tone_level(f, level, f_tone):
    """Peak level near the tone, the floor around it, and the tone's own level (floor removed), dB."""
    k = int(np.argmin(np.abs(f - f_tone)))
    lo, hi = max(k - 3, 0), min(k + 4, len(f))
    kp = lo + int(np.argmax(level[lo:hi]))
    ring = np.r_[max(kp - 30, 0):max(kp - 6, 0), min(kp + 7, len(f)):min(kp + 31, len(f))]
    floor = float(np.median(level[ring]))
    peak = float(level[kp])
    tone = db(max(undb(peak) - undb(floor), 1e-30))
    return kp, peak, floor, float(tone)


def span_step_counts(span, step, settle):
    """Per RF block: (block, mean counts over the step, mean PGA) - for the calibration, which fits the scale."""
    acc = {}
    for t, blocks in span:
        if step["t0"] + settle <= t < step["t1"]:
            for b, blk in enumerate(blocks):
                acc.setdefault(b, {"blk": blk, "c": [], "pga": []})
                acc[b]["c"].append(blk["spec"])
                acc[b]["pga"].append(blk["pga"])
    return {b: (v["blk"], np.mean(v["c"], axis=0), float(np.mean(v["pga"]))) for b, v in acc.items()}


def analyse_cal(rec, steps, settle=5.0, t_sys_k=None):
    """MON-SPAN against tones of known power at the F9P's antenna port.  Model: input-referred level
    L = c x counts - pga (dB), with L = P_dBm + b for a tone well over the floor.  Fits c (the integration manual
    says 0.25 dB a count), then b on the tone's own power (floor removed), and which bin convention holds."""
    steps = [s for s in steps if s["on"] and s["tone"] is not None and s["f_lo"] is not None]
    pts = []
    for s in steps:
        for b, (blk, counts, pga) in span_step_counts(rec["span"], s, settle).items():
            f = span_freqs(blk)
            if not (f[0] <= s["f_lo"] <= f[-1]):
                continue
            kp, peak, floor, _ = tone_level(f, counts, s["f_lo"])     # in counts here
            pts.append({"step": s["k"], "block": b, "tone_dbm": s["tone"], "f_mhz": s["f_lo"], "pga": pga,
                        "peak_counts": peak, "floor_counts": floor, "bin_peak": kp,
                        "bin127": int(np.argmin(np.abs(span_freqs(blk, 127) - s["f_lo"]))),
                        "bin128": int(np.argmin(np.abs(span_freqs(blk, 128) - s["f_lo"]))), "res_hz": blk["res"]})
    res = {}
    for b in sorted(set(p["block"] for p in pts)):
        q = [p for p in pts if p["block"] == b]
        ptone = np.array([p["tone_dbm"] for p in q])
        pk = np.array([p["peak_counts"] for p in q])
        fl = np.array([p["floor_counts"] for p in q])
        pga = np.array([p["pga"] for p in q])
        if (pk - fl > 12).sum() < 3:                             # 3 dB over the floor at 0.25 dB a count
            continue
        # joint fit of c (dB a count) and b: the tone's own level, floor removed, against its known power
        best = None
        for c in np.arange(0.15, 0.40, 0.0005):
            lp, lf = c * pk - pga, c * fl - pga
            use = lp - lf > 3
            if use.sum() < 3:
                continue
            tone_db = db(np.maximum(undb(lp) - undb(lf), 1e-30))
            off = float(np.mean(tone_db[use] - ptone[use]))
            cost = float(np.mean((tone_db[use] - ptone[use] - off) ** 2))
            if best is None or cost < best[0]:
                best = (cost, c, off)
        if best is None:
            continue
        c = best[1]
        lp, lf = c * pk - pga, c * fl - pga
        tone_db = db(np.maximum(undb(lp) - undb(lf), 1e-30))
        use = lp - lf > 3
        a2, b2 = np.polyfit(ptone[use], tone_db[use], 1)
        floor_db = float(np.median(lf))
        floor_dbm_bin = (floor_db - b2) / a2
        hit128 = np.mean([p["bin_peak"] == p["bin128"] for p in q])
        hit127 = np.mean([p["bin_peak"] == p["bin127"] for p in q])
        r = {"db_per_count": float(c), "level_db_per_dbm": float(a2), "offset_db": float(b2),
             "floor_level_db": floor_db, "floor_dbm_per_bin": float(floor_dbm_bin),
             "floor_dbm_hz_if_enbw_res": float(floor_dbm_bin - db(q[0]["res_hz"])), "res_hz": q[0]["res_hz"],
             "bin_ref": 128 if hit128 >= hit127 else 127, "n_steps": int(use.sum())}
        if t_sys_k:
            r["g_eff_db"] = r["floor_dbm_hz_if_enbw_res"] - (KT_DBM_HZ_1K + db(t_sys_k))
        res[str(b)] = r
    return res, pts


def cmd_cal(a):
    rec = read_ubx(a.ubx, a.time_offset)
    res, pts = analyse_cal(rec, read_schedule(a.schedule), a.settle, a.t_sys_k)
    if not res:
        sys.exit("need at least two tone steps 10 dB or more over the floor inside an RF block")
    for b, r in res.items():
        print(f"block {b}: {r['db_per_count']:.3f} dB/count (manual: 0.25); tone level = "
              f"{r['level_db_per_dbm']:.3f} x P_dBm + {r['offset_db']:.2f}; floor {r['floor_dbm_per_bin']:.1f} dBm/bin "
              f"at the F9P port ({r['floor_dbm_hz_if_enbw_res']:.1f} dBm/Hz if the bin's ENBW = res); bin reference "
              f"{r['bin_ref']}" + (f"; G_eff {r['g_eff_db']:.1f} dB" if "g_eff_db" in r else ""))
    write_json(os.path.join(out_dir(a), "span_cal.json"), {"blocks": res, "points": pts})


def analyse_span(rec, steps, settle=5.0, n0=N0_DEFAULT, cal=None, gain_db=None, rmin=0.3):
    dbpc = 0.25
    if cal:
        dbpc = float(np.median([v["db_per_count"] for v in cal["blocks"].values()]))
    bin_ref = int(list(cal["blocks"].values())[0]["bin_ref"]) if cal else 128
    per_bin, summary = [], []
    for s in steps:
        if not s["on"]:
            continue
        offs = neighbours_off(steps, s["k"])
        if not offs:
            continue
        on = span_step_mean(rec["span"], s, settle, dbpc)
        off = [span_step_mean(rec["span"], o, settle, dbpc) for o in offs]
        for b, (blk, lev_on, n) in on.items():
            refs = [m[b][1] for m in off if b in m]
            if not refs:
                continue
            lev_off = db(np.mean([undb(r) for r in refs], axis=0))
            f = span_freqs(blk, bin_ref)
            rise = lev_on - lev_off
            in_n = undb(rise) - 1
            psd = psd_at(s, f)
            with np.errstate(invalid="ignore", divide="ignore"):
                iso = np.where(rise > rmin, psd - n0 - db(np.maximum(in_n, 1e-12)), np.nan)
            for i in range(256):
                per_bin.append([s["k"], b, round(f[i], 3), round(float(rise[i]), 3),
                                round(float(db(max(in_n[i], 1e-12))), 2), None if np.isnan(iso[i]) else
                                round(float(iso[i]), 2)])
            for grp, (lo, hi) in GROUPS.items():
                m = (f >= lo) & (f <= hi) & np.isfinite(iso) & (rise < 20)
                if m.sum() >= 3:
                    summary.append({"step": s["k"], "block": b, "group": grp, "kind": "comb",
                                    "rise_db": float(np.median(rise[m])), "iso_db": float(np.median(iso[m])),
                                    "iso_spread_db": float(np.percentile(iso[m], 90) - np.percentile(iso[m], 10)),
                                    "n_bins": int(m.sum())})
            if s["tone"] is not None and s["f_lo"] is not None and f[0] <= s["f_lo"] <= f[-1]:
                kp, peak, floor, tone = tone_level(f, lev_on, s["f_lo"])
                # tone over the floor: I/N in one bin, G cancels; ENBW taken as res
                iso_tn = s["tone"] - (n0 + db(blk["res"]) + (tone - floor))
                row = {"step": s["k"], "block": b, "group": next((g for g, (lo, hi) in GROUPS.items()
                                                                  if lo <= s["f_lo"] <= hi), "-"),
                       "kind": "cw", "tone_over_floor_db": tone - floor, "iso_db": float(iso_tn)}
                if cal and str(b) in cal["blocks"]:
                    c = cal["blocks"][str(b)]
                    p_port = (tone - c["offset_db"]) / c["level_db_per_dbm"]
                    row["tone_at_f9p_dbm"] = float(p_port)
                    row["coupling_db"] = float(p_port - s["tone"])          # = G_eff - isolation
                    if gain_db is not None:
                        row["iso_abs_db"] = float(s["tone"] - p_port + gain_db)
                summary.append(row)
    return per_bin, summary


def cmd_span(a):
    rec = read_ubx(a.ubx, a.time_offset)
    steps = read_schedule(a.schedule)
    cal = json.load(open(a.cal)) if a.cal else None
    per_bin, summary = analyse_span(rec, steps, a.settle, a.n0, cal, a.gain_db)
    d = out_dir(a)
    tag = os.path.splitext(os.path.basename(a.ubx))[0]
    with open(os.path.join(d, tag + "_span_bins.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["step", "block", "f_mhz", "rise_db", "i_over_n_db", "iso_db"])
        w.writerows(per_bin)
    rows = [[r["step"], r["block"], r["group"], r["kind"], f1(r.get("rise_db", r.get("tone_over_floor_db")), 2),
             f1(r["iso_db"]), f1(r.get("iso_spread_db")), f1(r.get("coupling_db")), f1(r.get("iso_abs_db"))]
            for r in summary]
    md = md_table(["step", "block", "group", "kind", "rise or tone/floor dB", "isolation dB (vs N0)",
                   "10-90 % spread", "coupling dB (cal)", "isolation dB (cal + G)"], rows)
    print(md)
    open(os.path.join(d, tag + "_span.md"), "w").write(md + "\n")
    write_json(os.path.join(d, tag + "_span.json"), summary)


# ----------------------------------------------------------------------------------------------------------------
# rf: MON-RF per block per step
# ----------------------------------------------------------------------------------------------------------------
def analyse_rf(rec, steps, settle=5.0):
    rows = []
    for s in steps:
        acc = {}
        for t, blocks in rec["rf"]:
            if s["t0"] + settle <= t < s["t1"]:
                for blk in blocks:
                    acc.setdefault(blk["block"], []).append(blk)
        for b, v in sorted(acc.items()):
            rows.append({"step": s["k"], "state": "on" if s["on"] else "off", "waveform": s["waveform"],
                         "block": b, "agc": float(np.median([x["agc"] for x in v])),
                         "noise": float(np.median([x["noise"] for x in v])),
                         "cw": float(np.median([x["cw"] for x in v])), "jam_max": max(x["jam"] for x in v),
                         "ant_status": max(x["ant_status"] for x in v), "n": len(v)})
    return rows


def cmd_rf(a):
    rec = read_ubx(a.ubx, a.time_offset)
    rows = analyse_rf(rec, read_schedule(a.schedule), a.settle)
    md = md_table(["step", "state", "waveform", "block (0 = L1)", "agcCnt (0-8191)", "noisePerMS",
                   "cwSuppression (0-255)", "jammingState max", "antStatus (2 = OK)", "n"],
                  [[r["step"], r["state"], r["waveform"], r["block"], f1(r["agc"], 0), f1(r["noise"], 0),
                    f1(r["cw"], 0), r["jam_max"], r["ant_status"], r["n"]] for r in rows])
    print(md)
    tag = os.path.splitext(os.path.basename(a.ubx))[0]
    open(os.path.join(out_dir(a), tag + "_rf.md"), "w").write(md + "\n")


# ----------------------------------------------------------------------------------------------------------------
# gain: the LNA gain from noise floors (method B)
# ----------------------------------------------------------------------------------------------------------------
def read_xy(path):
    xs, ys = [], []
    with open(path) as f:
        for line in f:
            parts = line.replace(";", ",").replace("\t", ",").split(",")
            if len(parts) < 2:
                parts = line.split()
            try:
                x, y = float(parts[0]), float(parts[1])
            except (ValueError, IndexError):
                continue
            xs.append(x)
            ys.append(y)
    return np.array(xs), np.array(ys)


def noise_psd(path, a):
    f, y = read_xy(path)
    if a.units == "dbm_hz":
        psd = y.copy()
    else:
        psd = y - db(a.rbw_hz * a.enbw_factor) + (2.51 if a.detector == "log" else 0.0)
    if a.sa_floor:
        f2, y2 = read_xy(a.sa_floor)
        fl = np.interp(f, f2, y2)
        fl = fl if a.units == "dbm_hz" else fl - db(a.rbw_hz * a.enbw_factor) + (2.51 if a.detector == "log" else 0)
        margin = psd - fl
        psd = db(np.maximum(undb(psd) - undb(fl), undb(psd) * 1e-3))
        if np.median(margin) < 10:
            print(f"  warning: {os.path.basename(path)} is only {np.median(margin):.1f} dB over the analyzer's floor;"
                  " turn the preamp on or use less attenuation")
    return f / 1e6, psd + a.loss_db


def analyse_gain(f, n_hot, t_hot, n_cold=None, t_cold=None, nf_db=None):
    out = {}
    for grp, (lo, hi) in GROUPS.items():
        m = (f >= lo) & (f <= hi)
        if m.sum() < 3:
            continue
        nh = float(np.median(n_hot[m]))
        r = {"n_hot_dbm_hz": nh}
        if n_cold is not None:
            nc = float(np.median(n_cold[m]))
            y = undb(nh - nc)
            te = (t_hot - y * t_cold) / (y - 1)
            r.update({"n_cold_dbm_hz": nc, "y_db": nh - nc, "te_k": float(te),
                      "nf_db": float(db(1 + te / 290.0))})
        else:
            te = 290.0 * (undb(nf_db) - 1)
            r.update({"te_k": float(te), "nf_db_assumed": nf_db})
        r["g_db"] = float(nh - (KT_DBM_HZ_1K + db(t_hot + te)))
        out[grp] = r
    return out


def cmd_gain(a):
    f, nh = noise_psd(a.hot, a)
    nc = None
    if a.cold:
        f2, nc2 = noise_psd(a.cold, a)
        nc = np.interp(f, f2, nc2)
    res = analyse_gain(f, nh, a.t_hot, nc, a.t_cold, a.nf_db)
    # uncertainty: analyzer absolute, ENBW/detector, Te (Y-factor: T_cold +-20 K; else NF 1.5-3 dB), T_hot +-5 K
    for grp, r in res.items():
        if "y_db" in r:
            y = undb(r["y_db"])
            d_te = y * 20.0 / (y - 1)
        else:
            d_te = 290.0 * (undb(3.0) - undb(1.5)) / 2
        d_te_db = db((a.t_hot + r["te_k"] + d_te) / (a.t_hot + r["te_k"]))
        r["u_db"] = float(math.sqrt(a.sa_acc_db ** 2 + 0.2 ** 2 + d_te_db ** 2 + 0.07 ** 2))
    md = md_table(["group", "noise, absorber dBm/Hz", "Y dB", "Te K", "NF dB", "LNA gain G dB", "+- dB"],
                  [[g, f1(r["n_hot_dbm_hz"]), f1(r.get("y_db"), 2), f1(r["te_k"], 0),
                    f1(r.get("nf_db", r.get("nf_db_assumed")), 2), f1(r["g_db"], 2), f1(r["u_db"], 2)]
                   for g, r in res.items()])
    print(md)
    write_json(os.path.join(out_dir(a), "gain.json"), res)
    return res


# ----------------------------------------------------------------------------------------------------------------
# vna: isolation = G - S21
# ----------------------------------------------------------------------------------------------------------------
def read_s21(path):
    """Frequency (Hz) and complex S21 (CSV: magnitude only, from dB)."""
    if path.lower().endswith((".s2p", ".snp")):
        unit, fmt, f, s = 1e9, "MA", [], []
        nums = []
        for line in open(path):
            line = line.split("!")[0].strip()
            if not line:
                continue
            if line.startswith("#"):
                tok = line[1:].upper().split()
                unit = {"HZ": 1, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}.get(tok[0] if tok else "GHZ", 1e9)
                fmt = next((t for t in tok if t in ("MA", "DB", "RI")), "MA")
                continue
            nums += [float(x) for x in line.split()]
        arr = np.array(nums).reshape(-1, 9)
        f = arr[:, 0] * unit
        a1, a2 = arr[:, 3], arr[:, 4]
        if fmt == "RI":
            s = a1 + 1j * a2
        elif fmt == "DB":
            s = undb(a1 / 2) * np.exp(1j * np.radians(a2))
        else:
            s = a1 * np.exp(1j * np.radians(a2))
        return f, s
    f, y = read_xy(path)
    return f, undb(y / 2).astype(complex)


def time_gate(f, s, t0_ns, t1_ns):
    """Band-pass time gate on a uniform grid: window, IFFT, keep [t0, t1] ns, FFT, unwindow; edges unreliable."""
    if np.allclose(np.imag(s), 0):
        raise ValueError("time gating needs the phase of S21 (a .s2p file)")
    df = np.diff(f)
    if np.max(np.abs(df - df.mean())) > 1e-3 * df.mean():
        raise ValueError("time gating needs a uniform frequency grid")
    n = len(f)
    w = np.kaiser(n, 6.0)
    h = np.fft.ifft(s * w)
    t = np.arange(n) / (n * df.mean()) * 1e9
    gate = (t >= t0_ns) & (t <= t1_ns)
    g = np.fft.fft(h * gate)
    with np.errstate(divide="ignore", invalid="ignore"):
        sg = g / w
    edge = int(0.1 * n)
    sg[:edge] = np.nan
    sg[n - edge:] = np.nan
    return sg


def cmd_vna(a):
    f, s = read_s21(a.s21)
    f_mhz = f / 1e6
    s21_db = 20 * np.log10(np.abs(s))
    gated = None
    if a.gate_ns:
        t0, t1 = (float(x) for x in a.gate_ns.split(","))
        gated = 20 * np.log10(np.abs(time_gate(f, s, t0, t1)))
    g = np.full_like(f_mhz, np.nan)
    if a.gain_db is not None:
        g[:] = a.gain_db
    if a.gain_json:
        gj = json.load(open(a.gain_json))
        for grp, (lo, hi) in GROUPS.items():
            if grp in gj:
                g[(f_mhz >= lo) & (f_mhz <= hi)] = gj[grp]["g_db"]
    iso = g - s21_db + a.pad_db
    rows = []
    for grp, (lo, hi) in GROUPS.items():
        m = (f_mhz >= lo) & (f_mhz <= hi)
        if m.sum() < 2:
            continue
        r = [grp, f1(float(np.median(s21_db[m]))), f1(float(np.nanmedian(g[m]))),
             f1(float(np.nanmedian(iso[m]))), f1(float(np.nanmin(iso[m])))]
        if gated is not None:
            r.append(f1(float(np.nanmedian(g[m] - gated[m] + a.pad_db))))
        rows.append(r)
    head = ["group", "S21 median dB", "G dB", "isolation median dB", "isolation worst dB"]
    if gated is not None:
        head.append("isolation, gated dB")
    md = md_table(head, rows)
    print(md)
    tag = os.path.splitext(os.path.basename(a.s21))[0]
    with open(os.path.join(out_dir(a), tag + "_iso.csv"), "w", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["f_mhz", "s21_db", "g_db", "iso_db"] + (["iso_gated_db"] if gated is not None else []))
        for i in range(len(f)):
            w.writerow([round(f_mhz[i], 4), round(s21_db[i], 3), g[i], round(iso[i], 3)] +
                       ([round(g[i] - gated[i] + a.pad_db, 3)] if gated is not None else []))
    open(os.path.join(out_dir(a), tag + "_iso.md"), "w").write(md + "\n")
    return rows


# ----------------------------------------------------------------------------------------------------------------
# decide: which options pass at the measured isolation
# ----------------------------------------------------------------------------------------------------------------
GROUP_OF = {"L1/E1 (+-12 MHz)": "L1", "B1I": "L1", "G1": "L1", "L5/E5a": "L5", "E5b/B2I": "L2", "L2C": "L2",
            "G2": "L2"}
# FRONTEND.md 3.2 / build/gnss_timing/budget.json section 4: PSD at the jack, typical and worst board, dBm/Hz
BUILTIN_PSD = {
    "B 200-1100": {"today's pattern": {"L1/E1 (+-12 MHz)": (-157.8, -154.9), "G1": (-158.1, -154.9),
                                       "L5/E5a": (-123.0, -120.2), "E5b/B2I": (-129.2, -125.9),
                                       "L2C": (-133.1, -129.7), "G2": (-134.6, -130.8)},
                   "GNSS-notched pattern": {"L1/E1 (+-12 MHz)": (-168.7, -165.9), "G1": (-171.1, -168.0),
                                            "L5/E5a": (-133.2, -130.4), "E5b/B2I": (-140.0, -136.7),
                                            "L2C": (-142.2, -138.7), "G2": (-146.6, -142.8)}},
    "C 900-1875": {"today's pattern": {"G1": (-146.0, -144.1), "L5/E5a": (-103.2, -103.0),
                                       "E5b/B2I": (-103.2, -103.0), "L2C": (-102.9, -102.7), "G2": (-102.8, -102.5)},
                   "GNSS-notched pattern": {"G1": (-145.4, -143.5), "L5/E5a": (-103.4, -103.2),
                                            "E5b/B2I": (-122.6, -122.4), "L2C": (-122.4, -122.1),
                                            "G2": (-121.0, -120.8)},
                   "notched pattern + L2/L5 analog notches": {"G1": (-144.2, -142.1), "L5/E5a": (-132.2, -128.8),
                                                              "E5b/B2I": (-145.3, -142.0), "L2C": (-149.7, -146.4),
                                                              "G2": (-144.3, -141.5)}},
    "D 200-1875": {"today's pattern": {"B1I": (-171.1, -167.8), "G1": (-152.6, -149.9), "L5/E5a": (-107.8, -107.5),
                                       "E5b/B2I": (-107.8, -107.5), "L2C": (-107.7, -107.5), "G2": (-107.2, -107.0)},
                   "GNSS-notched pattern": {"B1I": (-164.9, -161.7), "G1": (-146.3, -143.6),
                                            "L5/E5a": (-107.1, -106.9), "E5b/B2I": (-125.5, -125.3),
                                            "L2C": (-124.6, -124.3), "G2": (-125.2, -125.0)},
                   "notched pattern + L2/L5 analog notches": {"B1I": (-160.9, -157.6), "G1": (-142.3, -139.8),
                                                              "L5/E5a": (-134.8, -132.1), "E5b/B2I": (-147.1, -144.6),
                                                              "L2C": (-150.2, -147.5), "G2": (-148.7, -146.1)}}}
DAC_INBAND = -107.5          # RFSOC_VS_ONEBIT.md 5: the band-D chirp at the jack through an LFCG-1800+, dBm/Hz


def option_table(dac_notch_db=63.0):
    """{band: {option: {group_name: (psd_typ, psd_worst)}}}: the pod (budget.json) plus 30k-bit and the DAC."""
    psd = {}
    if os.path.exists(BUDGET_JSON):
        si = json.load(open(BUDGET_JSON))["self_interference"]
        for band, opts in si.items():
            if band.startswith("A"):
                continue
            psd[band] = {"pod, " + o: {g: (v["psd_jack"], v["psd_jack_worst_board"]) for g, v in grp.items()
                                       if g in GROUP_OF} for o, grp in opts.items()}
    else:
        psd = {b: {"pod, " + o: g for o, g in opts.items()} for b, opts in BUILTIN_PSD.items()}
    # RFSOC_VS_ONEBIT.md 1.3/5: 30,000-bit band-D pattern, w 3000, no analog notch: L5 -31.4, L2 -29.4 dB from
    # the in-band -108.8 dBm/Hz
    psd["D 200-1875"]["pod, 30,000-bit noise-shaped pattern (w 3000), no analog notch"] = {
        "L5/E5a": (-140.2, -137.2), "E5b/B2I": (-138.2, -135.2), "L2C": (-138.2, -135.2), "G2": (-138.2, -135.2)}
    for band in ("C 900-1875", "D 200-1875"):
        g = {"L5/E5a": None, "E5b/B2I": None, "L2C": None, "G2": None, "G1": None}
        psd[band]["RFSoC DAC chirp, no digital notch"] = {k: (DAC_INBAND, DAC_INBAND) for k in g}
        nd = DAC_INBAND - dac_notch_db
        psd[band][f"RFSoC DAC chirp, digital notch {dac_notch_db:.0f} dB"] = {k: (nd, nd) for k in g}
    return psd


def iso_needed(psd, n0=N0_DEFAULT):
    """Isolation (dB) for 1 dB of C/N0 loss at a jack PSD."""
    return psd - n0 - IN_1DB


def cmd_decide(a):
    meas = {"L1": a.iso_l1, "L2": a.iso_l2, "L5": a.iso_l5}
    table = option_table(a.dac_notch_db)
    rows = []
    for band, opts in table.items():
        for opt, groups in opts.items():
            worst = {}
            for gname, (pt, pw) in groups.items():
                grp = GROUP_OF[gname]
                need = iso_needed(pw if a.worst_board else pt, a.n0)
                if grp not in worst or need > worst[grp][1]:
                    worst[grp] = (gname, need, pw if a.worst_board else pt)
            for grp, (gname, need, p) in sorted(worst.items()):
                m = meas.get(grp)
                if m is None:
                    verdict, loss = "-", None
                else:
                    eff = m - a.margin
                    loss = float(db(1 + undb(p - a.n0 - eff)))
                    verdict = "pass" if eff >= need else "FAIL"
                rows.append([band, opt, f"{grp} ({gname})", f1(p), f1(need), f1(m), f1(loss, 2), verdict])
    md = md_table(["band", "option", "worst signal in group", "PSD at jack dBm/Hz",
                   "isolation for 1 dB loss", "measured isolation", f"C/N0 loss at measured - {a.margin:g} dB",
                   "verdict"], rows)
    print(md)
    for band, ref in (("C", -102.9), ("D", -107.7)):
        for grp in ("L2", "L5"):
            m = meas.get(grp)
            if m is not None:
                need = ref - a.n0 - IN_1DB - (m - a.margin)
                print(f"band {band}, {grp}: a notch {max(need, 0):.1f} dB under the in-band PSD keeps the loss at 1 dB "
                      f"(one-bit pattern alone: about 17-19 dB at 6000 bits, 24-31 dB at 30,000 bits; "
                      f"+21-23 dB with the ceramic notches)")
    open(os.path.join(out_dir(a), "decide.md"), "w").write(md + "\n")


# ----------------------------------------------------------------------------------------------------------------
# figure: the decision chart
# ----------------------------------------------------------------------------------------------------------------
def cmd_figure(a):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, muted, grid, surface = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#fcfcfb"
    # fixed categorical slots (reference palette, light): the colour follows the option in every panel
    slots = {"today": "#2a78d6", "notch": "#eb6834", "ceramic": "#1baf7a", "dac": "#eda100",
             "dacn": "#e87ba4", "30k": "#008300"}
    names = {"today": "pod, today's 6000-bit pattern", "notch": "pod, L2-group notch in the pattern",
             "ceramic": "pod, pattern notch + L2/L5 ceramic notches",
             "30k": "pod, 30,000-bit noise-shaped pattern only",
             "dac": "RFSoC DAC, no digital notch", "dacn": f"RFSoC DAC, {a.dac_notch_db:.0f} dB digital notch"}
    table = option_table(a.dac_notch_db)
    key_of = {"pod, today's pattern": "today", "pod, GNSS-notched pattern": "notch",
              "pod, notched pattern + L2/L5 analog notches": "ceramic",
              "pod, 30,000-bit noise-shaped pattern (w 3000), no analog notch": "30k",
              "RFSoC DAC chirp, no digital notch": "dac"}
    iso = np.linspace(20, 90, 400)
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 9})
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 4.3), sharey=True, facecolor=surface)
    seen = {}
    for ax, band in zip(axes, ("B 200-1100", "C 900-1875", "D 200-1875")):
        ax.set_facecolor(surface)
        for opt, groups in table[band].items():
            k = key_of.get(opt, "dacn" if opt.startswith("RFSoC DAC chirp, digital") else None)
            if k is None:
                continue
            p = max(pt for g, (pt, pw) in groups.items() if GROUP_OF[g] == "L2")
            loss = db(1 + undb(p - N0_DEFAULT - iso))
            ls = (0, (5, 2)) if k.startswith("dac") else "-"      # the RFSoC dashed: a second cue besides colour
            ln, = ax.plot(iso, loss, color=slots[k], lw=2, ls=ls, solid_capstyle="round")
            seen[k] = ln
        for x, lab in ((32.2, "poor"), (54.7, "typical"), (80.2, "good")):
            ax.axvline(x, color=muted, lw=0.8, ls=(0, (3, 3)))
            ax.text(x + 0.6, 26, lab, color=ink2, fontsize=8, va="top")
        ax.axhline(1.0, color=ink2, lw=0.9)
        ax.text(21, 1.12, "1 dB", color=ink2, fontsize=8)
        ax.set_yscale("log")
        ax.set_ylim(0.03, 40)
        ax.set_xlim(20, 90)
        ax.set_title(f"band {band} MHz", color=ink, fontsize=10, loc="left")
        ax.set_xlabel("isolation, transmit jack to GNSS antenna element (dB)", color=ink2)
        ax.grid(color=grid, lw=0.6, which="major")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color("#c3c2b7")
        ax.tick_params(colors=ink2)
    axes[0].set_ylabel("C/N0 loss, worst L2-group signal (dB)", color=ink2)
    axes[0].set_yticks([0.03, 0.1, 0.3, 1, 3, 10, 30])
    axes[0].set_yticklabels(["0.03", "0.1", "0.3", "1", "3", "10", "30"])
    order = [k for k in ("today", "notch", "ceramic", "30k", "dac", "dacn") if k in seen]
    fig.legend([seen[k] for k in order], [names[k] for k in order], loc="upper center", ncol=3, frameon=False,
               fontsize=8.5, bbox_to_anchor=(0.5, 1.0), labelcolor=ink)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, dpi=150, facecolor=surface)
    print("wrote", FIG)


# ----------------------------------------------------------------------------------------------------------------
# selftest: synthetic receiver logs and instrument files
# ----------------------------------------------------------------------------------------------------------------
def _pvt(t, itow):
    tm = time.gmtime(int(t))
    p = bytearray(92)
    struct.pack_into("<IHBBBBBB", p, 0, itow, tm.tm_year, tm.tm_mon, tm.tm_mday, tm.tm_hour, tm.tm_min,
                     tm.tm_sec, 0x07)
    struct.pack_into("<i", p, 16, int(round((t - int(t)) * 1e9)))
    struct.pack_into("<BBBB", p, 20, 3, 0x81, 0, 24)
    return ubx_frame(0x01, 0x07, p)


def _sig(itow, sigs):
    p = bytearray(struct.pack("<IBBH", itow, 0, len(sigs), 0))
    for g, sv, sid, cno in sigs:
        p += struct.pack("<BBBBhBBBBHI", g, sv, sid, 0, 0, int(round(cno)), 7, 0, 0, 0, 0)
    return ubx_frame(0x01, 0x43, p)


def _span(blocks):
    p = bytearray(struct.pack("<BBH", 0, len(blocks), 0))
    for counts, span, res, center, pga in blocks:
        p += bytes(np.clip(np.round(counts), 0, 255).astype(np.uint8)) + struct.pack("<IIIB3x", span, res,
                                                                                       center, pga)
    return ubx_frame(0x0A, 0x31, p)


def _rf(blocks):
    p = bytearray(struct.pack("<BBH", 0, len(blocks), 0))
    for bid, agc, noise, cw in blocks:
        p += struct.pack("<BBBBI4sHHBbBbB3x", bid, 1, 2, 1, 0, b"\0" * 4, noise, agc, cw, 0, 0, 0, 0)
    return ubx_frame(0x0A, 0x38, p)


def _write_schedule(path, steps):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["utc_start", "utc_stop", "state", "waveform", "f_lo_mhz", "f_hi_mhz", "psd_jack_dbm_hz",
                    "tone_dbm", "note"])
        for st, t0, t1, wf, lo, hi, psd, tone in steps:
            w.writerow([t0, t1, st, wf, "" if lo is None else lo, "" if hi is None else hi,
                        "" if psd is None else psd, "" if tone is None else tone, ""])


def _synth_ubx(path, steps, t_start, iso_true, n0, conducted, rng):
    """A synthetic F9P log.  MON-SPAN's mapping: 0.25 x counts - pga = P_dBm(per bin, F9P port) + 90.
    conducted=False: tones and combs radiated from the jack through iso_true; True: tones at the F9P port."""
    sigs = [(0, k, 0, 45.0) for k in range(1, 9)] + [(2, k, 1, 44.0) for k in range(1, 7)] + \
           [(3, k, 0, 43.0) for k in range(1, 7)] + [(0, k, 3, 41.0) for k in range(1, 7)] + \
           [(2, k, 5, 41.5) for k in range(1, 5)] + [(6, k, 2, 40.0) for k in range(1, 5)]
    centers = {0: 1583.4e6, 1: 1228.0e6}
    f_bins = {b: (centers[b] + 128e6 * (np.arange(256) - 128) / 256) / 1e6 for b in centers}
    shape = {b: 30 * np.exp(-((f_bins[b] - f_bins[b].mean()) / 45.0) ** 4) for b in centers}   # passband, dB
    t_end = steps[-1][2]
    buf = bytearray()
    for sec in range(int(t_end - t_start)):
        tt = t_start + sec + 0.5
        itow = 100000000 + sec * 1000
        st, _, _, wf, lo, hi, psd, tone = next((s for s in steps if s[1] <= tt < s[2]), steps[-1])
        in_l2 = undb(psd - n0 - iso_true["L2"]) if (st == "on" and psd is not None) else 0.0
        buf += _pvt(tt, itow)
        out = []
        for g, sv, sid, cno in sigs:
            c = cno - (db(1 + in_l2) if SIG_GROUP[(g, sid)] == "L2" else 0.0) + rng.normal(0, 0.8)
            if c > 22:
                out.append((g, sv, sid, c))
        buf += _sig(itow, out)
        blocks = []
        for b in centers:
            pin = -140.0 + shape[b]                                  # noise per bin at the F9P port, dBm
            lin = undb(pin) * (1 + (in_l2 if b == 1 else 0) * ((f_bins[b] >= 1197) & (f_bins[b] <= 1257)))
            if b == 0 and st == "on" and tone is not None:
                k = int(np.argmin(np.abs(f_bins[b] - lo)))
                if conducted:
                    lin[k] += undb(tone)
                else:                                                # tone at the element over N0 in 500 kHz
                    lin[k] += undb(pin[k]) * undb(tone - iso_true["L1"] - (n0 + db(500e3)))
            level = db(lin) + rng.normal(0, 0.3, 256)
            pga = int(round(54 - min(12, max(0, (db(lin.sum()) - db(undb(pin).sum())) / 2))))
            blocks.append(((level + 90.0 + pga) / 0.25, 128000000, 500000, int(centers[b]), pga))
        buf += _span(blocks)
        buf += _rf([(0, 4000, 90, 5), (1, int(max(0, 4000 - 300 * db(1 + in_l2))), 95, 5)])
    open(path, "wb").write(buf)


def cmd_selftest(a):
    rng = np.random.default_rng(1)
    tmp = tempfile.mkdtemp(prefix="isotest_")
    n0, iso_true = N0_DEFAULT, {"L2": 52.0, "L1": 61.0}
    t0 = 1.8e9
    ok = True
    # ---- method A, radiated: OFF 60 s, then ON 40 s / OFF 30 s; the L2-group comb stepped, then L1 CW tones
    steps, t = [("off", t0, t0 + 60, "", None, None, None, None)], t0 + 60
    for psd in np.arange(-150, -104, 5.0):
        steps += [("on", t, t + 40, "l2comb", 1197.0, 1257.0, psd, None), ("off", t + 40, t + 70, "", None, None,
                                                                            None, None)]
        t += 70
    for tone in (-60.0, -50.0, -40.0):
        steps += [("on", t, t + 40, "cw", 1580.0, None, None, tone), ("off", t + 40, t + 70, "", None, None,
                                                                      None, None)]
        t += 70
    sched, ubx = os.path.join(tmp, "steps.csv"), os.path.join(tmp, "radiated.ubx")
    _write_schedule(sched, steps)
    _synth_ubx(ubx, steps, t0, iso_true, n0, False, rng)
    rec, steps_r = read_ubx(ubx), read_schedule(sched)
    rows, fits = analyse_cn0(rec, steps_r)
    got = fits.get("L2", {}).get("iso_db", float("nan"))
    print(f"cn0:  L2 isolation fitted {got:.2f} dB (injected {iso_true['L2']}), "
          f"{fits.get('L2', {}).get('n_steps', 0)} steps")
    ok &= abs(got - iso_true["L2"]) < 1.0
    per_bin, summ = analyse_span(rec, steps_r)
    comb = np.median([r["iso_db"] for r in summ if r["kind"] == "comb" and r["group"] == "L2"
                      and 1.0 < r["rise_db"] < 15])
    cw = np.median([r["iso_db"] for r in summ if r["kind"] == "cw"])
    print(f"span: L2 isolation from the rise {comb:.2f} dB; L1 CW tone over the floor {cw:.2f} dB "
          f"(injected {iso_true['L1']})")
    ok &= abs(comb - iso_true["L2"]) < 1.0 and abs(cw - iso_true["L1"]) < 1.5
    rf = analyse_rf(rec, steps_r)
    print(f"rf:   {len(rf)} step x block rows; L2 block AGC {max(r['agc'] for r in rf if r['block'] == 1):.0f} "
          f"to {min(r['agc'] for r in rf if r['block'] == 1):.0f}")
    # ---- method A3, conducted: tones at the F9P port, -125 to -85 dBm at 1580 MHz
    steps, t = [("off", t0, t0 + 30, "", None, None, None, None)], t0 + 30
    for tone in np.arange(-125, -84, 5.0):
        steps += [("on", t, t + 30, "cw", 1580.0, None, None, tone), ("off", t + 30, t + 45, "", None, None,
                                                                      None, None)]
        t += 45
    sched_c, ubx_c = os.path.join(tmp, "cal_steps.csv"), os.path.join(tmp, "conducted.ubx")
    _write_schedule(sched_c, steps)
    _synth_ubx(ubx_c, steps, t0, iso_true, n0, True, rng)
    cres, _ = analyse_cal(read_ubx(ubx_c), read_schedule(sched_c))
    c0 = cres.get("0", {})
    print(f"cal:  {c0.get('db_per_count', float('nan')):.3f} dB/count (0.25), offset "
          f"{c0.get('offset_db', float('nan')):.2f} dB (90), slope {c0.get('level_db_per_dbm', float('nan')):.3f} (1), "
          f"bin reference {c0.get('bin_ref')} (128)")
    ok &= abs(c0.get("db_per_count", 0) - 0.25) < 0.01 and abs(c0.get("offset_db", 0) - 90) < 1.0 \
        and c0.get("bin_ref") == 128
    # ---- method B, gain: absorber at 295 K and sky at 40 K, Te 170 K, G 30 dB, 1 dB of cable and bias tee
    G, TE, LOSS = 30.0, 170.0, 1.0
    f = np.linspace(1150e6, 1620e6, 471)
    for name, tk in (("hot", 295.0), ("cold", 40.0)):
        n = KT_DBM_HZ_1K + db(tk + TE) + G - LOSS + db(1e6 * 1.06) + rng.normal(0, 0.05, len(f))
        np.savetxt(os.path.join(tmp, name + ".csv"), np.c_[f, n], delimiter=",", header="Hz,dBm", comments="")
    ga = argparse.Namespace(hot=os.path.join(tmp, "hot.csv"), cold=os.path.join(tmp, "cold.csv"), t_hot=295.0,
                            t_cold=40.0, nf_db=None, rbw_hz=1e6, enbw_factor=1.06, detector="rms", units="dbm",
                            sa_floor=None, loss_db=LOSS, sa_acc_db=1.0, out=tmp)
    gres = cmd_gain(ga)
    ok &= abs(gres["L2"]["g_db"] - G) < 0.3 and abs(gres["L2"]["te_k"] - TE) < 15
    # ---- method B, VNA: S21 = G - 55 dB, a ground bounce 20 dB under it 12 ns later; gate 0-8 ns
    fv = np.linspace(900e6, 1900e6, 1601)
    s = undb((G - 55.0) / 2) * np.exp(-2j * np.pi * fv * 3e-9) * (1 + undb(-20 / 2) * np.exp(-2j * np.pi * fv * 12e-9))
    with open(os.path.join(tmp, "tx_gnss.s2p"), "w") as fo:
        fo.write("# HZ S RI R 50\n")
        for k in range(len(fv)):
            fo.write(f"{fv[k]:.0f} 0 0 {s[k].real:.6e} {s[k].imag:.6e} 0 0 0 0\n")
    va = argparse.Namespace(s21=os.path.join(tmp, "tx_gnss.s2p"), gain_db=G, gain_json=None, pad_db=0.0,
                            gate_ns="0,8", out=tmp)
    l2 = next(r for r in cmd_vna(va) if r[0] == "L2")
    ok &= abs(float(l2[-1]) - 55.0) < 0.5
    print("selftest", "PASSED" if ok else "FAILED", "(files in " + tmp + ")")
    if not ok:
        sys.exit(1)


# ----------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, schedule=True):
        p.add_argument("--ubx", required=True, help="receiver log (.ubx)")
        if schedule:
            p.add_argument("--schedule", required=True, help="step schedule CSV")
        p.add_argument("--settle", type=float, default=5.0, help="seconds dropped at the start of each step")
        p.add_argument("--time-offset", type=float, default=0.0, help="seconds added to receiver times")
        p.add_argument("--n0", type=float, default=N0_DEFAULT, help="N0 at the element, dBm/Hz")
        p.add_argument("--out", default=None)

    p = sub.add_parser("log")
    p.add_argument("--port", required=True)
    p.add_argument("--out", required=True, help="path prefix; a UTC stamp and .ubx are appended")
    p.add_argument("--rate", type=int, default=1, help="messages per navigation epoch")
    p.add_argument("--rawx", action="store_true", help="also RXM-RAWX and RXM-SFRBX")
    p.add_argument("--itfm", action="store_true", help="enable the interference monitor (CFG-ITFM-ENABLE, RAM)")
    p.add_argument("--duration", type=float, default=0, help="seconds; 0 = until Ctrl-C")
    p = sub.add_parser("ulg2ubx")
    p.add_argument("--ulg", required=True)
    p.add_argument("--out", default=None)
    p = sub.add_parser("cal")
    common(p)
    p.add_argument("--t-sys-k", type=float, default=None,
                   help="system temperature at the element (e.g. absorber K + Te) to turn the floor into G_eff")
    p = sub.add_parser("cn0")
    common(p)
    p.add_argument("--plot", action="store_true")
    p = sub.add_parser("span")
    common(p)
    p.add_argument("--cal", default=None, help="span_cal.json from `cal`")
    p.add_argument("--gain-db", type=float, default=None, help="G_eff at the F9P port, for absolute CW isolation")
    p = sub.add_parser("rf")
    common(p)
    p = sub.add_parser("gain")
    p.add_argument("--hot", required=True, help="SA trace, antenna under the absorber at --t-hot")
    p.add_argument("--cold", default=None, help="SA trace, antenna at the zenith sky (Y-factor)")
    p.add_argument("--t-hot", type=float, default=295.0)
    p.add_argument("--t-cold", type=float, default=40.0, help="sky + ground spill-over seen by the antenna, K")
    p.add_argument("--nf-db", type=float, default=2.0, help="assumed NF when there is no --cold")
    p.add_argument("--rbw-hz", type=float, default=1e6)
    p.add_argument("--enbw-factor", type=float, default=1.06, help="noise bandwidth / RBW (Gaussian RBW: 1.06)")
    p.add_argument("--detector", choices=["rms", "log"], default="rms", help="log averaging reads 2.51 dB low")
    p.add_argument("--units", choices=["dbm", "dbm_hz"], default="dbm")
    p.add_argument("--sa-floor", default=None, help="SA trace with its input terminated, same settings")
    p.add_argument("--loss-db", type=float, default=0.0, help="cable + bias tee from the antenna to the SA")
    p.add_argument("--sa-acc-db", type=float, default=1.0, help="the analyzer's absolute accuracy, dB")
    p.add_argument("--out", default=None)
    p = sub.add_parser("vna")
    p.add_argument("--s21", required=True)
    p.add_argument("--gain-db", type=float, default=None)
    p.add_argument("--gain-json", default=None, help="gain.json from `gain`")
    p.add_argument("--pad-db", type=float, default=0.0, help="pad not removed by the VNA's calibration")
    p.add_argument("--gate-ns", default=None, help="time gate t0,t1 in ns (needs a .s2p with phase)")
    p.add_argument("--out", default=None)
    p = sub.add_parser("decide")
    p.add_argument("--iso-l1", type=float, default=None)
    p.add_argument("--iso-l2", type=float, default=None)
    p.add_argument("--iso-l5", type=float, default=None)
    p.add_argument("--margin", type=float, default=3.0, help="dB taken off the measured isolation")
    p.add_argument("--worst-board", action="store_true", help="use the 400-board Monte Carlo's worst PSD")
    p.add_argument("--dac-notch-db", type=float, default=63.0, help="the DAC's measured GNSS notch depth")
    p.add_argument("--n0", type=float, default=N0_DEFAULT)
    p.add_argument("--out", default=None)
    p = sub.add_parser("figure")
    p.add_argument("--dac-notch-db", type=float, default=63.0)
    sub.add_parser("selftest")
    a = ap.parse_args()
    {"log": cmd_log, "ulg2ubx": cmd_ulg2ubx, "cal": cmd_cal, "cn0": cmd_cn0, "span": cmd_span, "rf": cmd_rf,
     "gain": cmd_gain, "vna": cmd_vna, "decide": cmd_decide, "figure": cmd_figure,
     "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    main()
