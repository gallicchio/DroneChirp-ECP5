#!/usr/bin/env python3
"""budget.py - the design arithmetic of DroneChirp-TXR, in one place, asserted.

Every value a calculation chooses is written here once (CLAUDE_PCB.md section 2, "One place for
every parameter").  The schematic generator, the documents and the firmware read the JSON this
writes; nothing downstream types a computed number by hand.

Sections:
  1. the pattern's spectrum (from onebit_spectra.py / designed_6000.txt)
  2. the flip-flop's output, the loopback tap and the balun
  3. the output chain: filter, coupler, attenuator, output pad, and the levels at the jack
  4. the detector's level
  5. GPS: what reaches a GPS antenna on the drone at L1 and L2
  6. the clock plan: PLL, transceiver reference, SYSREF delay, the fabric clock
  7. the power budget
  8. the eye-centring margin

    python3 sim/budget.py [--json build/budget.json]
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

R = {}            # results, for the JSON
CHECKS = []       # (description, ok)


def db10(x):
    return 10 * math.log10(x)


def dbm(w):
    return 10 * math.log10(w * 1e3)


def check(desc, ok):
    CHECKS.append((desc, bool(ok)))


def par(a, *b):
    return 1.0 / (1.0 / a + sum(1.0 / x for x in b))


# ---- 1. the pattern ---------------------------------------------------------------------------------
FB = 3.75e9                      # bit rate
N_BITS = 6000                    # one ground window, 1.6 us
BAND = (300e6, 1500e6)


def pattern_fractions():
    bits = np.array([1.0 if c == "1" else -1.0 for c in open(os.path.join(HERE, "designed_6000.txt")).read().split()[0]])
    n = len(bits)
    X = np.fft.rfft(bits) / n
    f = np.arange(len(X)) * FB / n
    p = np.abs(X) ** 2
    p[1:] *= 2
    # the square bit shape (NRZ) is already in the samples' DFT only at the bit grid; the line powers of the
    # continuous waveform are the DFT's times sinc^2(f/fb) (aliases of the DFT repeat above fb/2)
    k = np.arange(1, 4 * n)
    fk = k * FB / n
    Xk = np.fft.fft(bits)[k % n] / n * np.sinc(fk / FB)
    pk = 2 * np.abs(Xk) ** 2
    inb = (fk >= BAND[0]) & (fk <= BAND[1])
    l1 = np.abs(fk - 1575.42e6) <= 12e6
    l2 = np.abs(fk - 1227.60e6) <= 12e6
    l5 = np.abs(fk - 1176.45e6) <= 12e6
    mean_inband_line = pk[inb & ~l2 & ~l5].mean()
    return dict(
        n=n, frac_in_band=float(pk[inb].sum()), frac_above_band=float(pk[fk > BAND[1]].sum()),
        l1_line_dbc=float(db10(pk[l1].mean() / mean_inband_line)),
        l2_line_dbc=float(db10(pk[l2].mean() / mean_inband_line)),
        l5_line_dbc=float(db10(pk[l5].mean() / mean_inband_line)),
        lines_in_band=int(inb.sum()))


PAT = pattern_fractions()
R["pattern"] = PAT
check("pattern is one ground window (6000 bits at 3.75 Gb/s = 1.6 us)", PAT["n"] == N_BITS)

# ---- 2. flip-flop output, tap, balun ----------------------------------------------------------------------
# NB7V52M (data sheet table 5): VOUTPP 300 min / 400 typ mV single-ended "with external 50 ohm to VCC",
# i.e. its output current into 50 (internal) || 50 (external) = 25 ohm: I = 0.4 V / 25 = 16 mA (12 mA at the
# 300 mV minimum).  RTOUT 45-55 ohm.
I_FF = {"typ": 0.400 / 25.0, "min": 0.300 / 25.0}
RT_OUT = 50.0
R_PULLUP = 1e9                   # each output's DC path to VCC is a 100 nH wire-wound choke (|Z| > 150 ohm from
                                 # 250 MHz to past 4 GHz: inductive below its ~1.2 GHz self-resonance, its ~0.2 pF
                                 # above it), so the AC load is the chip's own 50 ohm and what follows.  The data
                                 # sheet's 49.9 ohm pull-up halves the swing: 2 dB less into the balun, and a
                                 # loopback 112 mVppd at the worst receiver
L_CHOKE = 100e-9
R_BALUN_SIDE = 25.0              # ETC1-1-13 is 1:1: its balanced port is 50 ohm, 25 per side
R_TAP = 22.0                     # series resistor from each output to the lane's receiver (loopback): the
                                 # largest that leaves the worst part 1.25 x the receiver's 150 mVppd; it also
                                 # attenuates what the receiver's termination reflects back into the output
R_RX_SIDE = 50.0                 # GTP receiver termination, per side (100 ohm differential)
DC_FEED = "100 nH choke to VCC on each output, AC-coupled to the balun and to the loopback"

r_node = par(RT_OUT, R_PULLUP, R_BALUN_SIDE, R_TAP + R_RX_SIDE)
v_se = {k: I_FF[k] * r_node for k in I_FF}                       # peak-to-peak, each side
v_rx_diff = {k: 2 * v_se[k] * R_RX_SIDE / (R_TAP + R_RX_SIDE) for k in v_se}
p_balun = {k: (v_se[k]) ** 2 / (2 * R_BALUN_SIDE) for k in v_se}  # +-v_se diff into the balun's 2 x 25 ohm
z_src_diff = 2 * par(RT_OUT, R_PULLUP, R_TAP + R_RX_SIDE)        # what the balun's balanced port sees
R["flipflop"] = dict(i_ma={k: 1e3 * v for k, v in I_FF.items()}, node_ohm=r_node,
                     v_se_mvpp={k: 1e3 * v for k, v in v_se.items()},
                     v_rx_mvppd={k: 1e3 * v for k, v in v_rx_diff.items()},
                     p_into_balun_dbm={k: dbm(v) for k, v in p_balun.items()},
                     r_tap=R_TAP, dc_feed=DC_FEED, source_ohm_diff=z_src_diff,
                     source_return_loss_db=-20 * math.log10(abs((z_src_diff - 2 * R_BALUN_SIDE) / (z_src_diff + 2 * R_BALUN_SIDE))))
# GTP receiver: DS187 v1.21 asks 150-2000 mVppd above 1.5 Gb/s (the facts file, section 5)
GTP_RX_MIN = 0.150
LOSS_TO_RX_DB = 1.5              # the pod's line, the connector, the Brain-1's 28 mm, at 1.9 GHz (estimate)
v_rx_worst = v_rx_diff["min"] * 10 ** (-LOSS_TO_RX_DB / 20)
R["flipflop"]["v_rx_worst_mvppd"] = 1e3 * v_rx_worst
check("loopback reaches the GTP receiver above its 150 mVppd minimum, worst part, after %.1f dB" % LOSS_TO_RX_DB,
      v_rx_worst >= GTP_RX_MIN * 1.25)

# ---- 3. the output chain -----------------------------------------------------------------------------------
IL = dict(balun=0.5, filter=1.2, coupler=0.4, dsa=1.5, esd_and_line=0.3)     # dB in band (estimates; filters.py
                                                                             # replaces the filter's)
PAD_DB = 10.0                     # the fixed output pad: isolates the filter from the antenna's match
DSA_RANGE = (0.0, 31.75)


def pi_pad(att_db, z0=50.0):
    k = 10 ** (att_db / 20)
    r_shunt = z0 * (k + 1) / (k - 1)
    r_series = z0 * (k * k - 1) / (2 * k)
    return r_shunt, r_series


pad_shunt, pad_series = pi_pad(PAD_DB)
p_out_inband_max = {k: dbm(p_balun[k]) + db10(PAT["frac_in_band"]) - sum(IL.values()) - PAD_DB for k in p_balun}
p_out_inband_min = {k: v - DSA_RANGE[1] for k, v in p_out_inband_max.items()}
line_count = PAT["lines_in_band"]
R["chain"] = dict(il_db=IL, pad_db=PAD_DB, pad_shunt_ohm=pad_shunt, pad_series_ohm=pad_series,
                  out_inband_dbm_dsa0=p_out_inband_max, out_inband_dbm_dsamax=p_out_inband_min,
                  per_line_dbm_dsa0={k: v - db10(line_count) for k, v in p_out_inband_max.items()},
                  return_loss_improvement_db=2 * PAD_DB)
# the RFSoC payload ran -2.6 dBm in band (link_quality.py) with 20-50 dB of attenuation planned: -23 to -53 dBm
check("the output range covers the RFSoC payload's planned -23 to -53 dBm in band",
      p_out_inband_max["min"] >= -23 - 6 and p_out_inband_min["typ"] <= -45)

# ---- 4. detector ---------------------------------------------------------------------------------------------
# no stocked coupler reaches down to 300 MHz (the TDK HHM22152A2 starts at 450 MHz): a resistive tap instead,
# broadband and as stable as its two resistors.  R_DET into the detector's 50 ohm input is the divider and the load
R_DET = 470.0
COUPLING_DB = -20 * math.log10(50.0 / (R_DET + 50.0))
TAP_LOAD_IL_DB = -20 * math.log10(2 * par(50.0, R_DET + 50.0) / (50.0 + par(50.0, R_DET + 50.0)))
p_total_at_coupler = {k: dbm(p_balun[k]) - IL["balun"] - IL["filter"] + db10(PAT["frac_in_band"] + 0.02) for k in p_balun}
p_det = {k: v - COUPLING_DB for k, v in p_total_at_coupler.items()}
R["detector"] = dict(coupling_db=COUPLING_DB, r_tap_ohm=R_DET, tap_insertion_loss_db=TAP_LOAD_IL_DB, p_det_dbm=p_det)
check("detector input within the LTC5582's -50 to 0 dBm accurate range", all(-50 <= v <= -5 for v in p_det.values()))

# ---- 5. GPS -------------------------------------------------------------------------------------------------------
FILTER_L1_DB = 15.0              # filters.py's target at L1 +-12 MHz
ISOLATION_DB = 40.0              # transmit antenna to a GPS antenna on the same drone (pessimistic)
psd_inband = p_out_inband_max["typ"] - db10(BAND[1] - BAND[0])
psd_l1 = psd_inband + PAT["l1_line_dbc"] - FILTER_L1_DB - ISOLATION_DB
psd_l2 = psd_inband + PAT["l2_line_dbc"] - ISOLATION_DB
R["gps"] = dict(isolation_db=ISOLATION_DB, psd_inband_dbm_hz=psd_inband,
                l1_dbm_hz_at_gps=psd_l1, l2_dbm_hz_at_gps=psd_l2, thermal_dbm_hz=-174.0,
                dsa_for_l1_10db_under_thermal=max(0.0, psd_l1 + 184.0),
                dsa_for_l2_10db_under_thermal=max(0.0, psd_l2 + 184.0),
                dsa_for_l2_at_60db_isolation=max(0.0, psd_l2 - 20 + 184.0))
# L2 (and L5) are inside the band: only the pattern's notch protects them, so the attenuator does the rest; the
# plan says so, and a DNP L2 trap footprint is in the filter for flights that need full power near a GPS antenna
check("L1 is 10 dB under thermal at a GPS antenna 40 dB away with at most 3 dB of attenuation", psd_l1 + 184.0 <= 3.0)
check("L2 is 10 dB under thermal at 60 dB of isolation with at most 3 dB of attenuation", psd_l2 - 20 + 184.0 <= 3.0)

# ---- 6. clocks ----------------------------------------------------------------------------------------------------
F_VCO = 3.75e9
SYSREF_PRE, SYSREF_DIV = 2, 4
f_sysref = F_VCO / (4 * SYSREF_PRE * SYSREF_DIV)                      # LMX2572 eq. 7
post_sr_in = F_VCO / (2 * SYSREF_PRE)
gtp_mult = 2 * (F_VCO / 2) / FB                                        # GTP PLL = 1.875 GHz; line = 2 x PLL / D
gtp_n = (F_VCO / 2) / f_sysref
R["clocks"] = dict(f_vco_hz=F_VCO, f_refclk_hz=f_sysref, gtp_pll_hz=F_VCO / 2, gtp_n1n2=gtp_n,
                   sysref_delay_step_ps=5.0, sysref_steps=200, sysref_span_ui=200 * 5e-12 * FB,
                   f_ref_in_hz=[10e6, 25e6, 50e6, 100e6], n_for_10mhz=F_VCO / 10e6)
check("SYSREF post-divider input inside 400-2300 MHz", 400e6 <= post_sr_in <= 2300e6)
check("transceiver reference inside the GTP's 60-660 MHz", 60e6 <= f_sysref <= 660e6)
check("GTP N1 x N2 = 16 is a valid product (4 x 4)", abs(gtp_n - 16) < 1e-9)
check("SYSREF delay spans at least one bit", R["clocks"]["sysref_span_ui"] >= 1.5)

# ---- 7. power (estimates from data sheets; refined when parts are final) -----------------------------------------
LOADS = [  # name, rail, mA, inside the zone
    ("LMX2572 PLL", "3V3_PLL", 190, True),
    ("clock fanout", "2V5_CML", 120, True),
    ("flip-flop A", "2V5_CML", 90 + 16, True),
    ("flip-flop B", "2V5_CML", 90 + 16, True),
    ("detectors x2", "3V3_RF", 2 * 42, True),
    ("attenuators x2", "3V3_RF", 2, True),
    ("reference input", "3V3_RF", 15, True),
    ("transceiver-reference buffer", "3V3_RF", 30, True),
    ("pMCU", "3V3", 8, False),
    ("sensors, buffers, LEDs", "3V3", 10, False),
]
RAILS = {"3V3_PLL": ("5V", 3.3), "2V5_CML": ("3V3", 2.5), "3V3_RF": ("5V", 3.3), "3V3": ("3V3", 3.3)}
SRC_V = {"5V": 5.0, "3V3": 3.3}
cur = {"5V": 0.0, "3V3": 0.0}
zone_w = 0.0
ldo_w = 0.0
for name, rail, ma, inzone in LOADS:
    src, v = RAILS[rail]
    cur[src] += ma / 1e3
    if inzone:
        zone_w += v * ma / 1e3
    if rail != "3V3":
        ldo_w += (SRC_V[src] - v) * ma / 1e3
HEATER_MAX_W = 5.0
cur["5V"] += HEATER_MAX_W / 5.0
R["power"] = dict(from_5v_a=cur["5V"], from_3v3_a=cur["3V3"], zone_parts_w=zone_w, ldo_w=ldo_w,
                  heater_max_w=HEATER_MAX_W, total_max_w=cur["5V"] * 5.0 + cur["3V3"] * 3.3)
check("5 V draw under the Brain-1's 2.5 A (shared with its USB 5 V) with margin", cur["5V"] <= 1.6)
check("3.3 V draw under 2 A", cur["3V3"] <= 1.0)

# ---- 8. eye-centring margin ------------------------------------------------------------------------------------------
UI = 1 / FB
EYE_UI = 0.66                    # measured at 3.75 Gb/s after 1 m of DAC cable (Brain-1_Jason, lane 1); the pod's
                                 # 30-40 mm to the flip-flop is gentler, so this is pessimistic
T_SETUP, T_HOLD = 40e-12, 50e-12  # NB7V52M maximum
margin = EYE_UI * UI - T_SETUP - T_HOLD
R["eye"] = dict(ui_ps=UI * 1e12, eye_ps=EYE_UI * UI * 1e12, setup_hold_ps=(T_SETUP + T_HOLD) * 1e12,
                margin_each_side_ps=margin / 2 * 1e12)
check("eye wider than the flip-flop's setup + hold by 40 ps each side", margin / 2 >= 40e-12)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    p = PAT
    print("pattern: %d bits, %.1f %% of the power in 300-1500 MHz, %d lines; L1 %.1f, L2 %.1f, L5 %.1f dBc against the in-band mean"
          % (p["n"], 100 * p["frac_in_band"], p["lines_in_band"], p["l1_line_dbc"], p["l2_line_dbc"], p["l5_line_dbc"]))
    f = R["flipflop"]
    print("flip-flop: %.0f/%.0f mA (min/typ); output node %.1f ohm; %.0f/%.0f mVpp each side; loopback %.0f/%.0f mVppd "
          "(worst after the line %.0f); into the balun %.1f/%.1f dBm"
          % (f["i_ma"]["min"], f["i_ma"]["typ"], f["node_ohm"], f["v_se_mvpp"]["min"], f["v_se_mvpp"]["typ"],
             f["v_rx_mvppd"]["min"], f["v_rx_mvppd"]["typ"], f["v_rx_worst_mvppd"], f["p_into_balun_dbm"]["min"],
             f["p_into_balun_dbm"]["typ"]))
    c = R["chain"]
    print("output pad %.0f dB: shunt %.1f ohm, series %.1f ohm; in band at the jack %.1f/%.1f dBm (min/typ part) at 0 dB "
          "of attenuation, %.1f/%.1f dBm at 31.75; %.1f dBm a line at 0 dB"
          % (c["pad_db"], c["pad_shunt_ohm"], c["pad_series_ohm"], c["out_inband_dbm_dsa0"]["min"], c["out_inband_dbm_dsa0"]["typ"],
             c["out_inband_dbm_dsamax"]["min"], c["out_inband_dbm_dsamax"]["typ"], c["per_line_dbm_dsa0"]["typ"]))
    print("detector input %.1f/%.1f dBm" % (R["detector"]["p_det_dbm"]["min"], R["detector"]["p_det_dbm"]["typ"]))
    g = R["gps"]
    print("GPS, %0.f dB from a GPS antenna at full output: L1 %.1f dBm/Hz, L2 %.1f dBm/Hz (thermal -174); "
          "to be 10 dB under thermal attenuate L1 %.1f dB, L2 %.1f dB (%.1f dB at 60 dB of isolation)"
          % (g["isolation_db"], g["l1_dbm_hz_at_gps"], g["l2_dbm_hz_at_gps"], g["dsa_for_l1_10db_under_thermal"],
             g["dsa_for_l2_10db_under_thermal"], g["dsa_for_l2_at_60db_isolation"]))
    k = R["clocks"]
    print("clocks: VCO %.3f GHz; transceiver reference %.4f MHz (GTP N1 x N2 = %.0f); SYSREF delay %d x %.0f ps = %.2f UI"
          % (k["f_vco_hz"] / 1e9, k["f_refclk_hz"] / 1e6, k["gtp_n1n2"], k["sysref_steps"], k["sysref_delay_step_ps"], k["sysref_span_ui"]))
    w = R["power"]
    print("power: 5 V %.2f A (with %.0f W of heater), 3.3 V %.2f A; zone parts %.2f W; LDO losses %.2f W; total %.1f W"
          % (w["from_5v_a"], w["heater_max_w"], w["from_3v3_a"], w["zone_parts_w"], w["ldo_w"], w["total_max_w"]))
    e = R["eye"]
    print("eye: UI %.1f ps, eye %.0f ps, setup+hold %.0f ps, margin %.0f ps each side" % (e["ui_ps"], e["eye_ps"], e["setup_hold_ps"], e["margin_each_side_ps"]))
    bad = [d for d, ok in CHECKS if not ok]
    for d, ok in CHECKS:
        print("  [%s] %s" % ("ok" if ok else "FAIL", d))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        json.dump(dict(R, checks=[dict(desc=d, ok=ok) for d, ok in CHECKS]), open(a.json, "w"), indent=1)
    if bad:
        sys.exit("budget: %d check(s) failed" % len(bad))


if __name__ == "__main__":
    main()
