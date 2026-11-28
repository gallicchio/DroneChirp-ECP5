"""The 5.8 GHz launches' geometry, shared by gen/routes.rf_voids (which draws the rule areas) and
tools/launch_check.py (which measures them in the gerbers); no KiCad import here so the check runs anywhere."""
LAUNCH_SMAS = ("J201", "J301", "J701", "J801")   # the two outputs and (the layout rework agent, 2026-11-26; S1 via the
#   coordinator) the two GNSS inputs: without voids In1-In3 came 0.2 mm from their 1.3 mm holes, about 2 pF and 1 dB of
#   noise figure at L1.  (REF IN and PPS IN are not RF launches)
LAUNCH_R = 2.2            # radius of the no-copper circle round each centre pin on In1, In2 and B.Cu, mm
RELIEF_PADS = []
VOID_MARGIN = 0.2         # In1 relieved this far beyond each pad's edge, mm
# The SMA centre pad on F.Cu (and B.Cu), from the SyzygyRadioDrivers launch study (SMABridgeTestAnalysis/
# FIELD_SOLVER.md section 15) re-simulated for this board's stack and connector (sim/launch/, docs/LAUNCH.md section 5):
# the pour kept 0.9 mm from the pad instead of the line's 0.25 mm CPWG gap is the one lever left after the voids
# (29 -> 19 % reflected at 5.8 GHz); the study's smaller pad is worth 2 % here and its taper nothing (a 1 mm taper
# from the pad's edge: -7.11 against -7.14 dB without, docs/LAUNCH.md 4.1; the study's own 1.0 mm taper was hidden
# inside its pad disc), so the pad is JLCPCB's plain 2.0 mm circle, symmetric under rotation.  The sweep that decided it: docs/LAUNCH.md section 4.
LAUNCH_PAD_OD = 2.0       # the centre pad's diameter, mm (JLCPCB's drawing: 2.0; the annulus on a 1.3 mm hole is 0.35)
LAUNCH_CLEAR = 0.9        # the top pour's clearance to the centre pad, mm: an F.Cu rule area (the line keeps its CPWG gap)
LAUNCH_TRACE_W = 0.29     # sim/rf_lines.RF_W
# (Layout agent 10, 2026-11-27; S4's model launch_sma e8_mmcx_v16f12_c, the coordinator's decision for every MMCX on the
# ECP5) the BWMMCX-KE through-hole jacks: as laid, 2.7 pF on the pin (S11 -5.8 dB to 1.875 GHz); with no fill within
# MMCX_VOID_R of the pin's centre on In1-In6 and B.Cu (the four ground legs' pads stay: they reach out past it) and the F
# pour MMCX_F_CLEAR from it, 1.18 pF (-12.3 dB to 1.875 GHz).  The TX2 direct ports (J1003/J1004, 5 Gb/s) also take a
# MMCX_NECK_W neck MMCX_NECK_L long from the pin pad's edge (series L: -10.6 dB to 2.5 GHz, the coordinator's fallback
# spec), then the 50 ohm line
MMCX_VOIDS = ("J1003", "J1004", "J1401", "J106", "J1402", "J1403", "J1404", "J1405", "J1406", "J1407", "J702", "J802")
MMCX_VOID_R = 1.6
MMCX_F_CLEAR = 1.2
MMCX_NECK = ("J1003", "J1004")
MMCX_NECK_W, MMCX_NECK_L, MMCX_PAD_OD = 0.12, 1.0, 1.52
