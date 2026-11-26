#!/usr/bin/env python3
"""baseband_convert.py - the drone's 2-bit baseband files -> GNSS-SDR inputs (ground side).

The recorder (tier b, GATEWARE.md section 3.2) writes, per lane and channel, one file in
GNSS-SDR's Two_Bit_Packed format (item_type=byte, sample_type=iq, big_endian_bytes=false:
four 2-bit items per byte, I0 Q0 I1 Q1, first item in bits 1:0; codes 00 +1, 01 +3,
10 -3, 11 -1) and a JSON sidecar.  GNSS-SDR can read those directly, but its one
internal sample rate (GNSS-SDR.internal_fs_sps) forces a resampler on the 6.25 MS/s
bands.  This script instead interpolates them exactly to the common rate (12.5 MS/s:
x2, a linear-phase FIR whose delay is removed to the sample) and writes 8-bit
interleaved files (item_type=ibyte), so all bands keep the gateware's common sample
lattice and GNSS-SDR needs no resampler.

    python3 baseband_convert.py SESSION.json         # convert one lane's files, write .conf
    python3 baseband_convert.py --selftest           # pack/unpack and alignment checks
"""
import os
import sys
import json
import argparse
import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import onebit_ddc as dd                       # noqa: E402

LUT2 = np.array([1, 3, -3, -1], np.int8)     # Two_Bit_Packed: code -> value


def unpack_two_bit_iq(b):
    items = np.stack([(b >> s) & 3 for s in (0, 2, 4, 6)], axis=1).reshape(-1)
    v = LUT2[items].astype(np.float32)
    return v[0::2] + 1j * v[1::2]


def interp(y, L, ntaps_per_phase=24):
    """Exact-delay polyphase interpolation by L (linear phase, delay removed)."""
    n = L * ntaps_per_phase + 1
    h = signal.firwin(n, 0.5 / L * 1.6, window=("kaiser", 8.0)) * L
    up = np.zeros(len(y) * L, complex)
    up[::L] = y
    z = signal.fftconvolve(up, h)[(n - 1) // 2:(n - 1) // 2 + len(up)]
    return z


def to_ibyte(z, rms_target=20.0):
    g = rms_target / np.sqrt(np.mean(np.abs(z) ** 2) / 2)
    q = np.clip(np.round(np.stack([z.real, z.imag], 1) * g), -127, 127).astype(np.int8)
    return q.reshape(-1)


GNSS_SDR_SIG = {  # per band: signals and their GNSS-SDR blocks (the user's gnss-sdr-analysis.py values)
    "L1": [("1C", 12, "GPS_L1_CA_PCPS_Acquisition", "GPS_L1_CA_DLL_PLL_Tracking", "GPS_L1_CA_Telemetry_Decoder"),
           ("1B", 10, "Galileo_E1_PCPS_Ambiguous_Acquisition", "Galileo_E1_DLL_PLL_VEML_Tracking",
            "Galileo_E1B_Telemetry_Decoder")],
    "L2C": [("2S", 10, "GPS_L2_M_PCPS_Acquisition", "GPS_L2_M_DLL_PLL_Tracking", "GPS_L2C_Telemetry_Decoder")],
    "L5": [("L5", 10, "GPS_L5i_PCPS_Acquisition", "GPS_L5_DLL_PLL_Tracking", "GPS_L5_Telemetry_Decoder"),
           ("5X", 10, "Galileo_E5a_Noncoherent_IQ_Acquisition_CAF", "Galileo_E5a_DLL_PLL_Tracking",
            "Galileo_E5a_Telemetry_Decoder")],
}


def gnss_sdr_conf(files, fs, out_rate_ms=100):
    """A multi-source GNSS-SDR configuration for one lane (one receiver = one antenna).
    files: list of (band, path, f_c_hz).  Check names against the installed GNSS-SDR."""
    L = ["[GNSS-SDR]", f"GNSS-SDR.internal_fs_sps={int(fs)}", f"GNSS-SDR.num_sources={len(files)}",
         "ControlThread.wait_for_flowgraph=false", ""]
    ch = 0
    chan_lines = []
    sig_lines = []
    for k, (band, path, fc) in enumerate(files):
        L += [f"SignalSource{k}.implementation=File_Signal_Source", f"SignalSource{k}.filename={path}",
              f"SignalSource{k}.item_type=ibyte", f"SignalSource{k}.sampling_frequency={int(fs)}",
              f"SignalSource{k}.freq={fc:.3f}", f"SignalSource{k}.repeat=false",
              f"SignalSource{k}.enable_throttle_control=false",
              f"SignalConditioner{k}.implementation=Signal_Conditioner",
              f"DataTypeAdapter{k}.implementation=Ibyte_To_Complex",
              f"InputFilter{k}.implementation=Pass_Through", f"InputFilter{k}.item_type=gr_complex",
              f"Resampler{k}.implementation=Pass_Through", f"Resampler{k}.item_type=gr_complex", ""]
        for sig, n, acq, trk, tel in GNSS_SDR_SIG[band]:
            sig_lines += [f"Channels_{sig}.count={n}",
                          f"Acquisition_{sig}.implementation={acq}", f"Acquisition_{sig}.item_type=gr_complex",
                          f"Acquisition_{sig}.doppler_max=6000", f"Acquisition_{sig}.pfa=0.001",
                          f"Tracking_{sig}.implementation={trk}", f"Tracking_{sig}.item_type=gr_complex",
                          f"Tracking_{sig}.dump=true", f"Tracking_{sig}.dump_filename=./trk_{sig}_",
                          f"TelemetryDecoder_{sig}.implementation={tel}", ""]
            for _ in range(n):
                chan_lines.append(f"Channel{ch}.signal={sig}")
                chan_lines.append(f"Channel{ch}.RF_channel_ID={k}")
                ch += 1
    L += ["Channels.in_acquisition=4"] + chan_lines + [""] + sig_lines
    L += ["Observables.implementation=Hybrid_Observables", "Observables.dump=true",
          "Observables.enable_carrier_smoothing=false", "",
          "PVT.implementation=RTKLIB_PVT", "PVT.positioning_mode=PPP_Kinematic",
          "PVT.enable_rx_clock_correction=false     ; receiver time stays the sample count",
          f"PVT.output_rate_ms={out_rate_ms}", f"PVT.rinexobs_rate_ms={out_rate_ms}",
          "PVT.rinex_version=3", "PVT.dump=true", "PVT.iono_model=Broadcast", "PVT.trop_model=Saastamoinen"]
    return "\n".join(L) + "\n"


def convert(session_json):
    S = json.load(open(session_json))
    base = os.path.dirname(os.path.abspath(session_json))
    fs = max(c["fs_out"] for c in S["channels"])
    out = []
    for c in S["channels"]:
        raw = np.fromfile(os.path.join(base, c["file"]), np.uint8)
        y = unpack_two_bit_iq(raw)
        L = int(round(fs / c["fs_out"]))
        z = interp(y, L) if L > 1 else y.astype(complex)
        p = os.path.join(base, os.path.splitext(c["file"])[0] + f"_{fs/1e6:g}M.ibyte")
        to_ibyte(z).tofile(p)
        out.append((c["band"], p, c["f_c"]))
        print("wrote", p, len(z), "samples")
    conf = os.path.join(base, f"gnss_sdr_lane{S['lane']}.conf")
    open(conf, "w").write(gnss_sdr_conf(out, fs))
    print("wrote", conf)


def selftest():
    rng = np.random.default_rng(5)
    # 1. pack/unpack round trip against onebit_ddc's packer
    v = rng.integers(-2, 2, size=(2, 1001))
    codes = (v[0] & 3, v[1] & 3)
    packed = dd.pack_two_bit_iq(codes[0].astype(np.uint8), codes[1].astype(np.uint8))
    back = unpack_two_bit_iq(packed)[:1001]
    assert np.array_equal(back.real, 2 * v[0] + 1) and np.array_equal(back.imag, 2 * v[1] + 1)
    # 2. the x2 interpolator keeps the time origin: a tone at 6.25 MS/s and the same tone
    #    sampled at 12.5 MS/s agree in phase at every common instant
    f = 0.9e6
    n = np.arange(20000)
    y = np.exp(2j * np.pi * f * n / 6.25e6)
    z = interp(y, 2)
    ref = np.exp(2j * np.pi * f * np.arange(len(z)) / 12.5e6)
    err = np.angle(z[1000:-1000] * np.conj(ref[1000:-1000]))
    assert np.max(np.abs(err)) < 1e-3, np.max(np.abs(err))
    print("selftest: 2-bit pack/unpack exact; x2 interpolation phase error "
          f"{np.max(np.abs(err))*1e3:.3f} mrad (time origin kept)")
    print(gnss_sdr_conf([("L1", "lane0_L1_12.5M.ibyte", dd.GNSS["L1"]),
                         ("L2C", "lane0_L2C_12.5M.ibyte", dd.GNSS["L2C"]),
                         ("L5", "lane0_L5_12.5M.ibyte", dd.GNSS["L5"])], 12.5e6).split("\n")[0:3])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("session", nargs="?")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.session:
        selftest()
    else:
        convert(a.session)
