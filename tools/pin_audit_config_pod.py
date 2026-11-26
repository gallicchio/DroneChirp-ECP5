# Pin audit config: ~/pcbs/DroneChirp-TXR, rev A (a SYZYGY TXR-2 pod for an Opal Kelly Brain-1: two GTP lanes
# retimed by NB7V52M flip-flops on a 3.75 GHz LMX2572 bit clock, then balun, filter, attenuator and SMA).  Not ordered.
#
#   python3 ../pin_audit.py DroneChirp-TXR.py -v > DroneChirp-TXR.out          (CLAUDE_PCB.md gates 1 and 2)
#
# The project keeps a copy as ~/pcbs/DroneChirp-TXR/tools/pin_audit_config.py (NETLIST relative there).
#
# Rev B (2026-11-23): PARTS tables for the PE42540, ADL5904, LTC6957-1, BGA524N6, LP5907-2.8 and HD3SS3212, and the
# +2V8_GNSS rail, from docs/research/REVB_PARTS.md; they apply once the netlist holds those parts.
#
# Netlist: the project's hardware/checks/netlist.net, Eeschema 10.0.7, 2026-11-22T12:34:25 (335 parts, 250 nets), after the
# 12:25:45 regeneration that turned the balun round (Q to T201/T301 pin 3, Q-bar to pin 5; see PAIRS); 12:34 changed only
# H3/H4 (M3 to M2).  Regenerate with
# `python3 gen/schematic.py && python3 tools/sch_check.py`.
#
# Sources: T = DroneChirp-TXR/datasheets/txt/<part>.txt, `pdftotext -layout` of datasheets/<part>.pdf; "file:line" is
# the line in that text (Q() below records each one).  sn74lvc1t45 (TI SCES515N) and pga-103+ (Mini-Circuits PGA-103+,
# 2025-02) were fetched from ti.com and minicircuits.com on 2026-11-22 into datasheets/ and converted the same way.
# SZ = datasheets/Syzygy-Specification-V1p1p1.txt.  gen/pintables.py was the lead; every range below was re-read.
#
# Workarounds for the shared engine (pin_audit.py, not edited):
#  * walk() crosses every two-pin resistor, so the 100 ohm across the LMX2572's OSCinP/M (R106) would make each line
#    reach both pins.  PASSTHRU maps value "100" pin-to-itself, so walks stop at it.  The other 100 ohm parts (R109-R114
#    ADCLK944 pull-downs to GND, R119/R120 across unused LMK1D1204 outputs, R504/R515/R526 heater bases) sit in no
#    checked line; a series 100 ohm added to a line later would show as "not reached", never as a false pass.
#  * The other two cross-pair terminations have a decoupled centre (U104's VAC_REF0; the P2C_CLK 2 x 49.9 ohm centre,
#    biased from VIO).  Both centres are real bias nodes and are in RAILS, where walks stop.
#  * PARTS is keyed by value, so a range cannot differ by instance: TPS7A9401 OUT is 3.30 V on U404/U405 and 2.535 V on
#    U406, and 74LVC1T45 DIR is high on U401 and low on U403.  Those tables carry the part's whole allowed range; the
#    per-instance values are derived in RAILS (each regulator's NR/SS resistor) and checked by hand in the comments.
#  * VARIANTS can only fit DNP parts.  The PGA-103+ option also needs R209/R309 (0 ohm bypass) removed; the variant
#    below leaves them in, which changes no power pin.
#  * Derived rails (bias dividers, internal nodes) are entered through _checked(): if the netlist no longer holds the
#    parts the arithmetic assumed, the net is left out of RAILS and its pins FAIL "rail voltage unknown".
import os
import sys

T = 'DroneChirp-TXR/datasheets/txt/'
SZ = 'DroneChirp-TXR/datasheets/Syzygy-Specification-V1p1p1.txt'
NETLIST = '../hardware/checks/netlist.net'                # relative to this file (tools/)
C = '/Control: connector, power, pMCU/'

CITES = []                                         # (file, line(s), quote): every data-sheet line this file quotes


def Q(name, line, quote, more=''):
    """'file:line "quote"' for the text conversion of datasheets/<name>.pdf, recorded in CITES."""
    path = name if name.startswith('DroneChirp-TXR/') else T + name
    CITES.append((path, str(line), quote))
    return '%s:%s "%s"%s' % (path, line, quote, more)


# ---- the netlist, read once here to guard the derived rails -------------------------------------------------------
def _read():
    path = NETLIST if os.path.isabs(NETLIST) else os.path.join(os.path.dirname(os.path.abspath(__file__)), NETLIST)
    m = sys.modules.get('__main__')
    if not hasattr(m, 'read_netlist'):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # tools/pin_audit.py, the engine (vendored)
        import pin_audit as m
    return m.read_netlist(path)


_COMPS, _NETS, _PINS = _read()
_NODES = dict(_NETS)


def _checked(net, rng, members):
    """{net: rng} if `net` holds exactly `members` [(ref, value or None, the net at its other pin or None)], else {}."""
    ok = {r for r, p, f, t in _NODES.get(net, [])} == {m[0] for m in members}
    for ref, value, other in members:
        ok = ok and (value is None or _COMPS.get(ref, {}).get('value') == value)
        ok = ok and (other is None or {n for (r, p), (n, f, t) in _PINS.items() if r == ref} - {net} == {other})
    if not ok:
        print('config: %s no longer matches %s: left out of RAILS' % (net, ', '.join(m[0] for m in members)))
    return {net: rng} if ok else {}


# ---- rails -------------------------------------------------------------------------------------------------------
# From the carrier (SZ Table 9; the brief's tolerances):
#   +5V_SZG 5.0 V +-10 %; +5V is it after F401 (1.5 A PTC): the PTC only drops, by its unknown resistance x the heater
#     current, so 4.5 V is optimistic at full heat (no PTC data sheet on disk).
#   +3V3_SZG 3.3 V +-5 %; +3V3 is it after FB401 (600R@100MHz; its DCR drop, likewise not on disk, is ignored).
#   VIO 3.3 V +-5 %: SZ:902-905 "Adjustable ... +-5% for all voltages"; the DNA asks for 3.30 V only
#     (firmware/src/gen/dna_image.h:19-20, DNA_VIO_MIN_10MV = DNA_VIO_MAX_10MV = 330).
# TPS7A9401 outputs: VOUT = INR/SS x RNR/SS - VOS.  INR/SS 150 uA +-1 % (tps7a94.txt:280-282, 1.2 V <= VOUT <= 5.1 V,
#   1.7 V <= VIN <= 5.5 V: +5V reaches 5.5 V, the edge), VOS +-2 mV (:289-292), RNR/SS +-1 % (0402WGF, "F"; the resistor
#   sheet is not on disk).
#   +3V3_PLL (U404, R412 22k) and +3V3_RF (U405, R415 22k): 3.300 x 0.99^2 - 0.002 .. 3.300 x 1.01^2 + 0.002 = 3.232-3.369
#   +2V5_CML (U406, R418 16.9k): 2.535 x 0.99^2 - 0.002 .. 2.535 x 1.01^2 + 0.002 = 2.482-2.588
#   Headroom (ROC VOUT max "VIN - VDO", tps7a94.txt:229; VDO 240 mV max at 1 A, :333-334): U404/U405 4.5 - 0.24 = 4.26 >
#   3.369; U406 3.135 - 0.24 = 2.895 > 2.588.
RAILS = {
    'GND': (0.0, 0.0),
    # rev B: the GNSS LNAs' LP5907-2.8, +-2 % (lp5907.txt:21)
    '+2V8_GNSS': (2.744, 2.856),
    '+5V_SZG': (4.50, 5.50),
    '+5V': (4.468, 5.50),
    '+3V3_SZG': (3.135, 3.465),
    '+3V3': (3.117, 3.465),
    'VIO': (3.135, 3.465),
    # the regulators' output nodes (their SNS is local) and the rails after each 50 mohm telemetry shunt: down by
    # I x R at most, 0.20 A (PLL), 0.15 A (RF), 0.20 A (CML) -> 10 / 8 / 10 mV
    C + 'ISNS_PLL': (3.232, 3.369),
    C + 'ISNS_RF': (3.232, 3.369),
    C + 'ISNS_CML': (2.482, 2.588),
    '+3V3_PLL': (3.222, 3.369),
    '+3V3_RF': (3.224, 3.369),
    '+2V5_CML': (2.472, 2.588),
    # the LM2776's -VIN (+3V3 at 3.117-3.465) less its 2.5 ohm and the 47 ohm filter at the switches' 0.4 mA and
    # VNEG_MON's 0.22 mA
    '-3V3': (-3.465, -3.08),
    'Net-(U601-VOUT)': (-3.465, -3.11),
    # the -3V3 monitor's divider (10 k to +3V3, 20 k to -3V3): +3V3 - (+3V3 - V-) / 3
    C + 'VNEG_MON': (0.92, 1.29),
    # the inputs' telemetry shunts: ISNS_5V is +5V_SZG after the PTC; +5V after 20 mohm at 1.6 A (32 mV); ISNS_3V3 is
    # +3V3_SZG after the ferrite; +3V3 after 50 mohm at 0.35 A (18 mV)
    C + 'ISNS_5V': (4.50, 5.50),
    C + 'ISNS_3V3': (3.135, 3.465),
    # I2C to the TMP117s (open drain, 4.7 k to +3V3): listed so the TMP117 ADD0 straps on SDA/SCL can be checked
    C + 'SNS_SCL': (0.0, 3.465),
    C + 'SNS_SDA': (0.0, 3.465),
}
# Bias and internal nodes.  1 % resistors throughout.
for u, r, c in (('U404', 'R412', 'C413'), ('U405', 'R415', 'C416')):          # NR/SS = 150 uA x 22k +-2 %
    RAILS.update(_checked('Net-(%s-NR{slash}SS)' % u, (3.234, 3.367), [(u, None, None), (r, '22k', 'GND'), (c, None, 'GND')]))
RAILS.update(_checked('Net-(U406-NR{slash}SS)', (2.484, 2.586), [('U406', None, None), ('R418', '16.9k', 'GND'), ('C419', None, 'GND')]))
# FB_PG = OUT x 1k / (10k + 1k): 3.232 x 0.99/11.09 .. 3.369 x 1.01/10.91; 2.482 .. 2.588 likewise
for u, rt, rb, out, rng in (('U404', 'R410', 'R411', C + 'ISNS_PLL', (0.288, 0.312)), ('U405', 'R413', 'R414', C + 'ISNS_RF', (0.288, 0.312)),
                            ('U406', 'R416', 'R417', C + 'ISNS_CML', (0.221, 0.240))):
    RAILS.update(_checked('Net-(%s-FB_PG)' % u, rng, [(u, None, None), (rt, '10k', out), (rb, '1k', 'GND')]))
# NB7V52M termination / R bias: +2V5_CML x 150 / (49.9 + 150), 1 % parts: 2.482 x 148.5/198.9 .. 2.588 x 151.5/200.9
# = 1.853 .. 1.952, widened by the inputs' worst-case DC current (nb7v52m.txt:206-207 IIH/IIL -250..250 uA, six pins)
# through the divider's 37 ohm: +-0.056 V.  (Stiffened from 1 k / 2.7 k after this audit's report.)
for u, ra, rb, c in (('U201', 'R201', 'R202', 'C207'), ('U301', 'R301', 'R302', 'C307')):
    RAILS.update(_checked('Net-(%s-R)' % u, (1.797, 2.008),
                          [(u, None, None), (ra, '49.9', '+2V5_CML'), (rb, '150', 'GND'), (c, '100nF', 'GND')]))
# ADCLK944 VREF = (VCC + 1)/2, typical only (adclk944.txt:95): (2.482 + 1)/2 .. (2.588 + 1)/2; VT tied to it, C125 only
RAILS.update(_checked('Net-(U103-VREF)', (1.741, 1.794), [('U103', None, None), ('C125', '100nF', 'GND')]))
# LMK1D1204 VAC_REF0: 0.9-1.375 V, given at VDD = 2.5 V only (lmk1d1204.txt:712); no 3.3 V row.  Centre of R113/R114.
RAILS.update(_checked('Net-(U104-VAC_REF0)', (0.9, 1.375),
                      [('U104', None, None), ('C132', '100nF', 'GND'), ('R113', '49.9', 'Net-(U104-IN0_P)'),
                       ('R114', '49.9', 'Net-(U104-IN0_N)')]))
# P2C_CLK termination centre: VIO x 10k / (20k + 10k) = 3.135 x 9.9/30.1 .. 3.465 x 10.1/29.9 (docs/INTERFACES.md:24)
RAILS.update(_checked('Net-(C401-Pad1)', (1.031, 1.171),
                      [('R403', '20k', 'VIO'), ('R404', '10k', 'GND'), ('C401', '100nF', 'GND'),
                       ('R401', '49.9', C + 'P2C_CLK_P'), ('R402', '49.9', C + 'P2C_CLK_N')]))
# LMX2572 bypass pins: internal nodes, "Bypass" in the pin table, no voltage given; each on its own capacitor only.
# Range: 0 to the part's own supply (+3V3_PLL).  The check shows only that each is on its own net, not tied to a rail.
for pin, cap in (('VbiasVCO', 'C114'), ('VregIN', 'C113'), ('VbiasVCO2', 'C115'), ('VrefVCO2', 'C116'),
                 ('VbiasVARAC', 'C117'), ('VrefVCO', 'C118'), ('VregVCO', 'C119')):
    RAILS.update(_checked('Net-(U102-%s)' % pin, (0.0, 3.369), [('U102', None, None), (cap, None, 'GND')]))


def gnd(name, src):
    return (name, 0.0, 0.0, src)


LMX_VCC = Q('lmx2572.txt', 390, 'VCC Supply voltage 3 3.3 3.5 V', ' (6.5 EC; the ROC table has no supply row)')
LMX_BYP = Q('lmx2572.txt', 334, 'VCC Power supply voltage –0.3 3.6 V', ' (abs max; no rating of its own for bypass pins)')
NB_VCC = Q('nb7v52m.txt', 48, 'Operating Range: VCC = 1.71 V to 2.625 V with VEE = 0 V')
NB_VT = (Q('nb7v52m.txt', 203, 'VCMR Input Common Mode Range (Differential Configuration, Note 9) 1050 VCC − 50 mV') +
         '; the AC-coupled D and CLK inputs sit at their VT pin; VCC min 2.482')
TPS = 'tps7a94.txt'
STM = 'stm32g071cb.txt'

PARTS = {
    'LMX2572': {         # TI LMX2572RHAR, VQFN-40 (U102), on +3V3_PLL
        **{p: (n, 3.0, 3.5, LMX_VCC + '; pin ' + Q('lmx2572.txt', ln, '%s %s Supply' % (n, p)))
           for p, n, ln in (('7', 'VccDIG', 315), ('11', 'VccCP', 314), ('15', 'VccMASH', 316), ('21', 'VccBUF', 313),
                            ('26', 'VccVCO2', 318), ('37', 'VccVCO', 317))},
        **{p: gnd('GND', Q('lmx2572.txt', '264-267', '2, 4, 25, 31, ... Ground VCO ground. ... 34, 39')) for p in ('2', '4', '25', '31', '34', '39')},
        **{p: gnd('GND', Q('lmx2572.txt', 268, '6, 14, 40 Ground Digital ground')) for p in ('6', '14', '40')},
        '13': gnd('GND', Q('lmx2572.txt', 269, '13 Ground Charge pump ground')),
        'EP': gnd('DAP', Q('lmx2572.txt', 263, 'DAP — Ground RF ground.')),
        **{p: (n, 0.0, 3.6, LMX_BYP + '; pin ' + Q('lmx2572.txt', ln, '%s %s Bypass' % (n, p)))
           for p, n, ln in (('3', 'VbiasVCO', 310), ('10', 'VregIN', 322), ('27', 'VbiasVCO2', 312), ('29', 'VrefVCO2', 320),
                            ('33', 'VbiasVARAC', 308), ('36', 'VrefVCO', 319), ('38', 'VregVCO', 324))},
        # ramp inputs, unused, strapped low
        '30': ('RampClk', 0.0, 0.4, Q('lmx2572.txt', 527, 'VIL Low-level input voltage 0.4') + '; pin ' + Q('lmx2572.txt', 274, 'RampClk 30 Input')),
        '32': ('RampDir', 0.0, 0.4, Q('lmx2572.txt', 527, 'VIL Low-level input voltage 0.4') + '; pin ' + Q('lmx2572.txt', 277, 'RampDir 32 Input')),
    },
    'NB7V52M': {         # onsemi NB7V52MMNG, QFN-16 (U201, U301), on +2V5_CML
        '12': ('VCC', 1.71, 2.625, NB_VCC + '; pin ' + Q('nb7v52m.txt', 113, '12 VCC − Positive Supply Voltage. (Note 2)')),
        '9': gnd('VEE', Q('nb7v52m.txt', 110, '9 VEE − Negative Supply Voltage. (Note 2)')),
        'EP': gnd('EP', Q('nb7v52m.txt', 125, 'nected to VEE on the PC board.') + ' (EP, :122)'),
        '1': ('VTD', 1.05, 2.432, NB_VT + '; pin ' + Q('nb7v52m.txt', 94, '1 VTD − Internal 50 W Termination Pin for D')),
        '4': ('VTD_N', 1.05, 2.432, NB_VT + '; pin ' + Q('nb7v52m.txt', 101, '4 VTD − Internal 50 W Termination Pin for D')),
        '5': ('VTCLK', 1.05, 2.432, NB_VT + '; pin ' + Q('nb7v52m.txt', 102, '5 VTCLK − Internal 50 W Termination Pin for CLK')),
        '8': ('VTCLK_N', 1.05, 2.432, NB_VT + '; pin ' + Q('nb7v52m.txt', 109, '8 VTCLK − Internal 50 W Termination Pin for CLK')),
        # R is the threshold for R-bar, driven single-ended (Note 7): Vth 1.0 .. VCC - 0.1 at VCC min 2.482
        '13': ('VTR', 1.0, 2.382, Q('nb7v52m.txt', 195, 'Vth Input Threshold Reference Voltage Range (Note 7) 1000 VCC − 100 mV') +
               '; pin ' + Q('nb7v52m.txt', 114, '13 VTR − Internal 50 W Termination Pin for R')),
        '14': ('R (threshold)', 1.0, 2.382, Q('nb7v52m.txt', 195, 'Vth Input Threshold Reference Voltage Range (Note 7) 1000 VCC − 100 mV') +
               '; ' + Q('nb7v52m.txt', 217, '7. Vth is applied to the complementary input when operating in single−ended mode.')),
        # CML outputs, DC-fed through L201/L202 (L301/L302): their own VCC, inside the I/O abs max
        **{p: (n, -0.5, 2.982, Q('nb7v52m.txt', 152, 'VIO Positive Input/Output Voltage VEE = 0 V −0.5 v VIO v VCC + 0.5') +
               ' at VCC min 2.482; Note 5 :215 "CML outputs loaded with 50 W to VCC"') for p, n in (('11', 'Q'), ('10', 'Q_N'))},
    },
    'ADCLK944': {        # ADI ADCLK944BCPZ, LFCSP-16 (U103), on +2V5_CML
        **{p: ('VCC', 2.375, 3.63, Q('adclk944.txt', 134, 'Supply Voltage Requirement VCC − VEE 2.375 3.63 V') +
               '; pin ' + Q('adclk944.txt', 251, '8, 13 VCC Positive Supply Pin.')) for p in ('8', '13')},
        **{p: gnd('VEE', Q('adclk944.txt', 249, '5, 16 VEE Negative Supply Pin.')) for p in ('5', '16')},
        'EP': gnd('EPAD', Q('adclk944.txt', 255, 'EPAD The exposed pad must be connected to VEE.')),
        '3': ('VREF', 0.0, 2.482, Q('adclk944.txt', 171, 'Voltage Reference (VREF) VCC to VEE') + ' (abs max, VCC min 2.482); pin ' +
              Q('adclk944.txt', 247, '3 VREF Reference Voltage. This pin provides the reference voltage for biasing ac-coupled CLK')),
        # VT tied to VREF: the AC-coupled inputs' common mode, VEE + 1.35 .. VCC - 0.1 at VCC min
        '2': ('VT', 1.35, 2.382, Q('adclk944.txt', 82, 'Input Common-Mode Voltage VICM VEE + 1.35 VCC − 0.1 V') +
              '; pin ' + Q('adclk944.txt', 246, '2 VT Center Tap. This pin provides the center tap of a 100 Ω input resistor')),
    },
    'LTC6957-2': {       # ADI LTC6957IMS-2, MSOP-12, no exposed pad (U101), on +3V3_RF
        '2': ('V+', 3.15, 3.45, Q('ltc6957_6957fb.txt', 305, 'V+ V+ Operating Supply Voltage Range l 3.15 3.3 3.45 V') +
              ' (LTC6957-2 table); ' + Q('ltc6957_6957fb.txt', 1192, 'V+ (Pin 2): Supply Voltage (3.15V to 3.45V)')),
        '5': gnd('GND', Q('ltc6957_6957fb.txt', 1201, 'GND (Pin 5): Ground.')),
        # SD2 high disables OUT2 (unused); SD1 low enables OUT1 (:309 "Both Outputs Disabled (SD1 = SD2 = H)")
        '7': ('SD2', 3.05, 3.45, Q('ltc6957_6957fb.txt', 331, 'VIH High Level SD or FILT Input Voltage l V+ – 0.4 V') +
              ' (V+ - 0.4 at V+ max 3.45; tied to V+ itself); ' + Q('ltc6957_6957fb.txt', 1205, 'SD1, SD2 (Pin 12, Pin 7): Output Enable Control.')),
        '12': ('SD1', 0.0, 0.4, Q('ltc6957_6957fb.txt', 332, 'VIL Low Level SD or FILT Input Voltage l 0.4 V')),
    },
    'LMK1D1204': {       # TI LMK1D1204RGTR, VQFN-16 (U104), on +3V3_RF
        '5': ('VDD', 3.135, 3.465, Q('lmk1d1204.txt', 511, '3.3V supply 3.135 3.3 3.465') + ' (:512 "VDD Core supply voltage"); pin ' +
              Q('lmk1d1204.txt', 453, 'VDD 5 15 P Device Power Supply (1.8V or 2.5V or 3.3V)')),
        '1': gnd('GND', Q('lmk1d1204.txt', '456-457', '1 1 GND G Ground')),
        'EP': gnd('DAP', Q('lmk1d1204.txt', 460, 'DAP DAP GND Die Attach Pad. Connect to the PCB ground plane')),
        '8': ('VAC_REF0', -0.3, 3.435, Q('lmk1d1204.txt', 481, 'VO Output voltage –0.3 VDD + 0.3 V') + ' (VDD min 3.135); pin ' +
              Q('lmk1d1204.txt', 422, 'VAC_REF0 8 11 Bias voltage output for capacitive coupled inputs.')),
    },
    'LTC5582': {         # ADI LTC5582IDD, DFN-10 (U203, U303), on +3V3_RF
        '1': ('VCC', 3.1, 3.5, Q('ltc5582.txt', 208, 'Supply Voltage 3.1 3.3 3.5 V') + '; pin ' + Q('ltc5582.txt', 686, 'VCC (Pin 1): Power Supply Pin.')),
        '5': gnd('GND', Q('ltc5582.txt', 707, 'GND (Pin 5, Exposed Pad Pin 11): Circuit Ground Return')),
        'EP': gnd('EP', Q('ltc5582.txt', 707, 'GND (Pin 5, Exposed Pad Pin 11): Circuit Ground Return')),
        '9': ('EN', 1.0, 3.8, Q('ltc5582.txt', 202, 'EN Input High Voltage (On) l 1 V') + '; abs max ' +
              Q('ltc5582.txt', 79, 'Enable Voltage..................................–0.3V to VCC + 0.3V') + ' (tied to VCC itself)'),
        '7': gnd('RT2', Q('ltc5582.txt', '686-687', 'RT2 (Pin 7): Optional Control Pin for 2nd-Order Output ... Connect this pin to ground to')),
        '8': gnd('RT1', Q('ltc5582.txt', '696-697', 'Temperature Compensation. Connect this pin to ground ... to disable it.')),
    },
    'PE43711': {         # pSemi PE43711, QFN-24 (U204, U304), on +3V3_RF, serial mode
        '2': ('VDD', 2.3, 5.5, Q('pe43711.txt', 104, 'Supply voltage, VDD 2.3 – 5.5 V') + '; pin ' + Q('pe43711.txt', 779, '2 VDD Supply voltage')),
        '3': ('P/S', 1.17, 3.6, Q('pe43711.txt', 108, 'Digital input high 1.17 – 3.6 V') + '; ' +
              Q('pe43711.txt', 388, 'If the DSA powers up in serial mode ( = high)') + ' (P/S overbar lost in the text)'),
        **{p: gnd('GND', Q('pe43711.txt', 783, '4, 6–13, 15 GND Ground')) for p in ('4', '6', '7', '8', '9', '10', '11', '12', '13', '15')},
        'EP': gnd('EP', Q('pe43711.txt', '808-809', 'Pad GND Exposed pad. Ground for proper operation.')),
        **{p: (n, -0.3, 0.6, Q('pe43711.txt', 110, 'Digital input low -0.3 – 0.6 V') + '; ' +
               Q('pe43711.txt', 369, 'When using the DSA in serial mode, ground all parallel control inputs.'))
           for p, n in (('1', 'C0.25'), ('19', 'C16'), ('20', 'C8'), ('21', 'C4'), ('22', 'C2'), ('23', 'C1'), ('24', 'C0.5'))},
    },
    'TPS7A9401': {       # TI TPS7A9401DSCR, WSON-10 (U404 +3V3_PLL, U405 +3V3_RF from +5V; U406 +2V5_CML from +3V3)
        **{p: ('IN', 1.7, 5.7, Q(TPS, 228, 'VIN Input supply voltage range 1.7 5.7 V') + ' (ROC); pin ' + Q(TPS, 156, 'IN 1, 2 P'))
           for p in ('1', '2')},
        '3': ('EN_UV', 1.25, 6.0, Q(TPS, 368, 'VIH(EN_UV) EN_UV trip point rising (turn-on) VIN = 1.7 V, no load 1.20 1.22 1.25 V') +
              '; abs max ' + Q(TPS, 188, 'IN, PG, EN_UV –0.3 6.0') + ' (tied to IN)'),
        '5': ('FB_PG', -0.3, 1.5, Q(TPS, 189, 'FB_PG –0.3 1.5') + ' (abs max); pin ' + Q(TPS, 151, 'FB_PG 5 I')),
        '7': ('NR/SS', -0.3, 6.0, Q(TPS, 192, 'NR/SS, SNS –0.3 6.0') + ' (abs max); pin ' + Q(TPS, 159, 'NR/SS 7 I')),
        '8': ('SNS', -0.3, 6.0, Q(TPS, 192, 'NR/SS, SNS –0.3 6.0') + ' (abs max); pin ' + Q(TPS, 166, 'SNS 8 I')),
        # one table for three instances: the part's output range; each instance's own voltage is RAILS' derivation
        **{p: ('OUT', 0.4, 5.5, Q(TPS, 229, 'VOUT Output voltage range 0.4 VIN - VDO V') + ' (ROC min); ' +
               Q(TPS, 288, 'VOUT Output voltage range 0 5.5 V') + ' (EC max); pin ' +
               Q(TPS, 161, 'OUT 9, 10 O Regulated output pin')) for p in ('9', '10')},
        '6': gnd('GND', Q(TPS, 154, 'GND 6 G Ground pin')),
        'EP': gnd('Thermal pad', Q(TPS, 169, 'Thermal pad G') + ' (:168 "The thermal pad is electrically connected to the GND pin")'),
    },
    'STM32G071CBU6': {   # ST STM32G071CBU6, UFQFPN-48 (U407), on +3V3; KiCad's STM32G081CBUx symbol, same pins
        '4': ('VBAT', 1.55, 3.6, Q(STM, 3191, 'VBAT Backup operating voltage - 1.55 3.6 V') + '; pin ' + Q(STM, 2046, 'VBAT 4')),
        '5': ('VREF+', 2.0, 3.6, Q(STM, 5000, 'Positive reference VDDA ≥ 2 V 2 - VDDA') + ' (Table 58; max VDDA, the same rail here); abs max ' +
              Q(STM, 3119, 'VREF+ External voltage on VREF+ pin -0.3 Min(VDD + 0.4, 4.0) V') + '; pin ' + Q(STM, 2047, 'VREF+ 5')),
        '6': ('VDD/VDDA', 1.7, 3.6, Q(STM, 3184, 'VDD Standard operating voltage - 1.7(1) 3.6 V') + '; pin ' + Q(STM, 2048, 'VDD/VDDA 6')),
        '7': gnd('VSS/VSSA', Q(STM, 2049, 'VSS/VSSA 7') + '; ' + Q(STM, 3155, 'All main power (VDD/VDDA, VBAT) and ground (VSS/VSSA) pins must always be connected')),
        '49': gnd('EP (VSS)', Q(STM, '7391-7392', 'There is an exposed die pad on the underside of the UFQFPN48 package. It is recommended to connect and solder this back-side pad to PCB ground.')),
    },
    'TMP117': {          # TI TMP117AIDRVR, WSON-6, thermal pad not on the footprint (U505-U508), on +3V3
        '5': ('V+', 1.8, 5.5, Q('tmp117.txt', 232, 'V+ Supply voltage, TA = -55 °C to 150 °C 1.8 3.3 5.5 V') + '; pin ' + Q('tmp117.txt', 194, 'V+ 5 B1 I Supply voltage')),
        '2': gnd('GND', Q('tmp117.txt', 191, 'GND 2 B2 — Ground')),
        '4': ('ADD0', 0.0, 5.5, Q('tmp117.txt', 234, 'VI/O SCL, SDA, ALERT and ADD0 0 5.5 V') + '; ' +
              Q('tmp117.txt', 187, 'ADD0 4 C1 I Address select. Connect to GND, V+, SDA, or SCL.')),
    },
    'TLV9064': {         # TI TLV9064IPWR, TSSOP-14 (U501), single supply +3V3
        '4': ('V+', 1.8, 5.5, Q('tlv9064.txt', 590, 'VS Supply voltage (VS = [V+] – [V–]) 1.8 5.5 V') + ' (V- grounded); pin ' + Q('tlv9064.txt', 469, 'V+ 4 2 3 I Positive (high) supply')),
        '11': gnd('V-', Q('tlv9064.txt', 468, 'V– 11 11 10 I or — Negative (low) supply or ground (for single-supply operation)')),
        # channel D drives the fourth heater group (2026-11-22): its inputs are signals, like A-C's, not checked here
    },
    '74LVC1G08': {       # TI SN74LVC1G08DCKR, SC70-5: U202/U302 on +2V5_CML, U502-U504 on +3V3
        '5': ('VCC', 1.65, 5.5, Q('sn74lvc1g08.txt', '195-196', 'Operating 1.65 5.5 VCC Supply voltage V') + '; pin ' + Q('sn74lvc1g08.txt', 136, 'VCC 5 6 5 Power pin')),
        '3': gnd('GND', Q('sn74lvc1g08.txt', 134, 'GND 3 3 3 Ground')),
    },
    '74LVC1G17': {       # TI SN74LVC1G17DCKR, SC70-5 (U402), on +3V3
        '5': ('VCC', 1.65, 5.5, Q('sn74lvc1g17.txt', '194-195', 'Operating 1.65 5.5 VCC Supply voltage V') + '; pin ' + Q('sn74lvc1g17.txt', 135, 'VCC 5 6 A2 A2 Power terminal')),
        '3': gnd('GND', Q('sn74lvc1g17.txt', 133, 'GND 3 3 C1 B1 Ground')),
        '1': ('NC', None, None, Q('sn74lvc1g17.txt', 131, 'NC 1 1, 5 A1, B2 – Not connected')),
    },
    '74LVC1T45': {       # TI SN74LVC1T45DCKR, SC70-6 (U401 TX_EN in, U403 PPS out): VCCA = VIO, VCCB = +3V3
        '1': ('VCCA', 1.65, 5.5, Q('sn74lvc1t45.txt', 214, 'VCCA 1.65 5.5') + ' (ROC); pin ' + Q('sn74lvc1t45.txt', 105, 'VCCA 1 P SYSTEM-1 supply voltage (1.65V to 5.5V)')),
        '6': ('VCCB', 1.65, 5.5, Q('sn74lvc1t45.txt', 216, 'VCCB 1.65 5.5') + ' (ROC); pin ' + Q('sn74lvc1t45.txt', 110, 'VCCB 6 P SYSTEM-2 supply voltage (1.65V to 5.5V)')),
        '2': gnd('GND', Q('sn74lvc1t45.txt', 106, 'GND 2 G Device GND')),
        # one table for both: the input range.  U401 DIR = VIO >= VIH 2 V (:233), A to B (:804); U403 DIR = GND <= VIL
        # 0.8 V (:250), B to A (:803).  Both as intended (docs/INTERFACES.md section 1).
        '5': ('DIR', 0.0, 5.5, Q('sn74lvc1t45.txt', 252, 'VI Input voltage 0 5.5 V') + '; ' +
              Q('sn74lvc1t45.txt', 109, 'DIR 5 I GND (low level) determines B-port to A-port direction.')),
    },
    're:PGA-103\\+.*': {  # Mini-Circuits PGA-103+, SOT-89 (U205, U305; DNP), biased through L201/L301 from +3V3_RF
        '2': gnd('GND', Q('pga-103+.txt', '188-189', 'GND 2,4') + ' (pin 4, the tab, is pad 2 of the SOT-89-3 footprint)'),
        '3': ('RF-OUT & DC-IN', 3.0, 5.2, Q('pga-103+.txt', 129, 'Device Operating Voltage +4.8 +5.0 +5.2 +3.0 V') +
              ' (characterised at VD = +3 V (typ) and +5 V (4.8-5.2); the pod runs it at +3V3_RF, between the two: '
              'the gain at 1 GHz is 15.8 dB at 3 V against 16.2 at 5 V, ' + Q('pga-103+.txt', 87, '1.0 14.7 16.2 18.0 15.8') +
              '); abs max ' + Q('pga-103+.txt', 152, 'DC Voltage on Pin 3 +6 V') +
              '; pin ' + Q('pga-103+.txt', 185, 'RF-OUT and DC-IN 3')),
    },
    'INA3221': {         # TI INA3221AIRGVR, VQFN-16 (U410, U411: rail telemetry), on +3V3
        '4': ('VS', 2.7, 5.5, Q('ina3221.txt', 224, 'Operating supply voltage 2.7 5.5 V') + '; pin ' + Q('ina3221.txt', 171, 'VS 4 Analog Power supply, 2.7V to 5.5V.')),
        '16': ('VPU', 0.0, 5.5, Q('ina3221.txt', 170, 'VPU 16 Analog input Pull-up supply voltage used to bias power valid output circuitry.') + ' (tied to VS)'),
        '3': gnd('GND', Q('ina3221.txt', 153, 'GND 3 Analog Ground')),
        'EP': gnd('Thermal pad', Q('ina3221.txt', '174-175', 'Thermal Pad This pad must be connected to ground or left floating.')),
    },
    'TMP1075': {         # TI TMP1075DGKR, VSSOP-8 (U510-U513: temperature telemetry), on +3V3
        '8': ('V+', 1.7, 5.5, Q('tmp1075.txt', 270, 'TMP1075 1.7 5.5 V') + ' (Supply voltage, Recommended Operating Conditions)'),
        '4': gnd('GND', Q('tmp1075.txt', 215, 'GND 4 2 Ground')),
    },
    'ADRF5040': {        # ADI ADRF5040BCPZ-R7, LFCSP-24 (U206, U207, U306, U307: the band banks' SP4T switches).  VDD on +3V3,
                         # the same rail as the pMCU and the 74LVC2G14 that drive V1 / V2 (adrf5040.txt:694-697: V1 and V2
                         # only after VDD is up); VSS on -3V3 (the LM2776, U601).  The symbol calls pin 14 VNEG.
        '17': ('VDD', 3.0, 3.6, Q('adrf5040.txt', 138, 'Positive Supply Voltage (VDD) 3.0 3.6 V') + '; pin ' +
               Q('adrf5040.txt', 312, '17 VDD Positive Supply Voltage.')),
        '14': ('VNEG (VSS)', -3.6, -3.0, Q('adrf5040.txt', 139, 'Negative Supply Voltage (VSS) −3.6 −3.0 V') + '; pin ' +
               Q('adrf5040.txt', 309, '14 VSS Negative Supply Voltage Pin.')),
        **{n: gnd('GND', Q('adrf5040.txt', '301-302', '1, 2, 4 to 7, 9, 10, 12, 13, 18, 19, 21, 22, 24 GND Ground.'))
           for n in ('1', '2', '4', '5', '6', '7', '9', '10', '12', '13', '18', '19', '21', '22', '24')},
        'EP': gnd('EPAD', Q('adrf5040.txt', 317, 'EPAD Exposed Pad. The exposed pad must be connected to the RF/dc ground of the PCB.')),
    },
    'LM2776': {          # TI LM2776DBVR, SOT-23-6 (U601): -3.3 V for the switches, from +3V3
        '3': ('VIN', 2.7, 5.5, Q('lm2776.txt', 198, 'Input voltage 2.7 5.5 V') + '; pin ' + Q('lm2776.txt', 149, '3 VIN Input/Power Power supply positive voltage input.')),
        '2': gnd('GND', Q('lm2776.txt', 148, '2 GND Ground Power supply ground input.')),
        '1': ('VOUT', -5.5, 0.0, Q('lm2776.txt', 147, '1 VOUT Output/Power Negative voltage output.') +
              ' (an output: -VIN; listed so its net is checked against the switches\' range after the 47 ohm)'),
    },
    'PE4259': {          # pSemi PE4259-63, SC-70-6 (U206, U207, U306, U307: the band switches), on +2V5_CML.  +3V3_RF
                         # (3.232-3.369) would exceed the 3.3 V maximum; CTRL comes from a 74LVC2G14 on the same rail
                         # because it may not exceed VDD + 0.3 V (pe4259.txt:63)
        '6': ('VDD', 1.8, 3.3, Q('pe4259.txt', 86, 'Power supply voltage, VDD 1.8 3.0 3.3 V') + '; pin ' +
              Q('pe4259.txt', '365-367', '6 or VDD This pin supports two interface ... Single-pin control mode: A')),
        '2': gnd('GND', Q('pe4259.txt', 353, '2 GND Ground connection.')),
    },
    '74LVC2G14': {       # TI SN74LVC2G14DCKR, SC70-6 (U208, U308: the band selects' inverters), on +2V5_CML
        '5': ('VCC', 1.65, 5.5, Q('sn74lvc2g14.txt', '173-174', 'Operating 1.65 5.5 VCC Supply voltage V') + '; pin ' +
              Q('sn74lvc2g14.txt', 124, 'VCC 5 P Power Pin')),
        '2': gnd('GND', Q('sn74lvc2g14.txt', 123, 'GND 2 G') + ' (the pdftotext pin table shifts the description column; '
                 'the package figure, ' + Q('sn74lvc2g14.txt', 93, 'GND 2 5 VCC') + ', agrees: pin 2 is GND)'),
    },
    # ---- rev B (2026-11-23; docs/research/REVB_PARTS.md).  Value-keyed like the rest; absent from a rev-A netlist. ----
    'PE42540': {         # pSemi PE42540G-Z, LGA-32 (the band switches, 4 a board), VDD on +3V3 with the pMCU that drives V1/V2;
                         # VSS_EXT grounded: the internal negative generator, so no -3.3 V rail
        '27': ('VDD', 3.0, 3.55, Q('pe42540.txt', 124, 'Supply voltage, VDD 3.0 3.3 3.55 V') + '; pin ' + Q('pe42540.txt', 482, '27 VDD Supply voltage')),
        '31': gnd('VSS_EXT', Q('pe42540.txt', 501, 'negative voltage generator, connect VSS_EXT (pin 31) to GND.') +
                  ' (the alternative, -VDD, is not on this board)'),
        **{n: gnd('GND', Q('pe42540.txt', '467-471', '1, 3–6, 8, 9–12, 14–17, 19–22, 24–26, 28, 32 GND Ground'))
           for n in ('1', '3', '4', '5', '6', '8', '9', '10', '11', '12', '14', '15', '16', '17', '19', '20', '21', '22', '24', '25', '26', '28', '32')},
        'EP': gnd('GND (pad)', Q('pe42540.txt', 493, 'Pad GND Exposed pad. Ground for proper operation.')),
    },
    'ADL5904': {         # ADI ADL5904ACPZN-R7, LFCSP-16 (the detectors, 2 a board), on +3V3_RF; ENBL tied to VPOS
        **{p: ('VPOS', 3.15, 3.45, Q('adl5904.txt', 347, 'Supply Voltage 3.15 3.3 3.45 V') + ' (POWER SUPPLY INTERFACE); pin ' +
               Q('adl5904.txt', 432, '5, 7 VPOS The supply voltage range = 3.3 V ±10%.') + ' (the table is the stricter)') for p in ('5', '7')},
        '11': gnd('GND', Q('adl5904.txt', 439, '11 GND Device Ground.')),
        'EP': gnd('EPAD', Q('adl5904.txt', 449, 'EPAD Exposed Pad. Connect the exposed pad to a low impedance thermal and electrical ground plane.')),
        '14': ('ENBL', 2.0, 3.45, Q('adl5904.txt', 343, 'Voltage Level to Enable 2 VPOS V') + ' (VPOS max 3.45; tied to VPOS itself)'),
    },
    'LTC6957-1': {       # ADI LTC6957IMS-1, MSOP-12 (the reference squarer, rev B), on +3V3_RF; LVPECL out, 150 ohm pull-downs
        '2': ('V+', 3.15, 3.45, Q('ltc6957_6957fb.txt', 200, 'V+ V+ Operating Supply Voltage Range RLOAD = 50Ω to (V+– 2V) l 3.15 3.3 3.45 V') +
              ' (LTC6957-1 table); ' + Q('ltc6957_6957fb.txt', 1192, 'V+ (Pin 2): Supply Voltage (3.15V to 3.45V)')),
        '5': gnd('GND', Q('ltc6957_6957fb.txt', 1201, 'GND (Pin 5): Ground.')),
        '7': ('SD2', 3.05, 3.45, Q('ltc6957_6957fb.txt', 227, 'VIH High Level SD or FILT Input Voltage l V+ – 0.4 V') +
              ' (the -1 table; tied to V+); ' + Q('ltc6957_6957fb.txt', 1205, 'SD1, SD2 (Pin 12, Pin 7): Output Enable Control.')),
        '12': ('SD1', 0.0, 0.4, Q('ltc6957_6957fb.txt', 228, 'VIL Low Level SD or FILT Input Voltage l 0.4 V')),
    },
    'BGA524N6': {        # Infineon BGA524N6, TSNP-6 (the GNSS LNAs, 8 a board), on +2V8_GNSS; PON tied to the same rail
        '2': ('VCC', 1.5, 3.3, Q('bga524n6.txt', 341, 'Supply voltage VCC 1.5 – 3.3 V') + ' (Table 5, VCC = 2.8 V); pin ' +
              Q('bga524n6.txt', 215, '2 VCC DC supply')),
        '6': ('PON', 1.0, 2.856, Q('bga524n6.txt', 347, 'Power On voltage Vpon 1.0 – Vcc V ON-mode') +
              ' (VCC = +2V8_GNSS, 2.856 V max: PON may not exceed the LNA\'s own VCC; abs max ' +
              Q('bga524n6.txt', 241, 'Voltage at pin PON VPON -0.3 – VCC + 0.3 V') + ')'),
        '1': gnd('GND', Q('bga524n6.txt', 214, '1 GND Ground')),
        '4': gnd('GND', Q('bga524n6.txt', 217, '4 GND Ground')),
    },
    'LP5907-2.8': {      # TI LP5907MFX-2.8, SOT-23-5: +2V8_GNSS from +3V3
        '1': ('IN', 2.2, 5.5, Q('lp5907.txt', 199, 'VIN Input supply voltage 2.2 5.5 V')),
        '3': ('EN', 0.0, 5.5, Q('lp5907.txt', 200, 'VEN Enable input voltage 0 5.5 V')),
        '2': gnd('GND', Q('lp5907.txt', '138-148', 'Table 4-2. Pin Functions: X2SON, SOT-23 ... GND 2')),
        '5': ('OUT', 2.744, 2.856, Q('lp5907.txt', 21, 'Output voltage tolerance: ±2%') + ' of 2.8 V (an output: listed so its net is checked)'),
    },
    'HD3SS3212': {       # TI HD3SS3212IRKSR, VQFN-20 (the RX mux), on +3V3; OEn tied low (always on)
        '6': ('VCC', 2.7, 3.6, Q('hd3ss3212.txt', 297, 'VCC Supply voltage 2.7 3.6 V')),
        '2': ('OEn', -0.1, 0.8, Q('hd3ss3212.txt', 299, 'Vil Input low voltage (SEL, OEn pins) –0.1 0.8 V') + ' (tied to GND: always enabled)'),
        **{p: gnd('GND', Q('hd3ss3212.txt', 237, 'GND 5, 11, 20 G Ground')) for p in ('5', '11', '20')},
        'EP': gnd('Thermal pad', Q('hd3ss3212.txt', 1275, 'The package thermal pad must be soldered to the printed circuit board') +
                  ' (RKS0020A note 3)'),
    },
    'SYZYGY TXR-2 (Brain-1 Port B)': {   # J1, Samtec QTH-020-01-F-D-DP-A: the pod's supply pins (SZ Table 4, TXR-2)
        '2': ('+5V', 4.5, 5.5, Q(SZ, 885, '5V supply voltage +5.0 VDC ±10%') + '; pin ' + Q(SZ, 390, '1 SCL 2 +5V')),
        '40': ('+3.3V', 3.135, 3.465, Q(SZ, 896, '3.3V supply voltage +3.3 VDC ±5%') + '; pin ' + Q(SZ, 409, '39 VIO1 40 +3.3V')),
        '39': ('VIO1', 3.135, 3.465, Q(SZ, '902-905', 'VIO supply voltage Adjustable in 10 mV steps. ... ±5% for all voltages') +
               ' at the 3.30 V the DNA asks for; pin ' + Q(SZ, 409, '39 VIO1 40 +3.3V')),
        '0': gnd('GND (blade)', Q(SZ, 564, 'Transceiver Pod Samtec QTH-020-01-F-D-DP-A High-speed ground plane header terminal')),
    },
}

DNP = {}
VARIANTS = {
    'PGA-103+ on A': ['U205', 'L201', 'C218', 'C219'],     # the amplifier with its choke and DC blocks (R209 stays in)
    'PGA-103+ on B': ['U305', 'L301', 'C318', 'C319'],
}

PASSTHRU = {'100': {'1': '1', '2': '2'}}                  # R106 across OSCinP/M; see the header

SERIES_C = {'C201', 'C202', 'C301', 'C302',               # TXn_P/N -> flip-flop D/D_N
            'C208', 'C210', 'C308', 'C310',               # flip-flop Q/Q_N (via 22 ohm) -> RXn_P/N
            'C209', 'C211', 'C309', 'C311',               # flip-flop Q/Q_N -> balun secondary
            'C105', 'C106',                               # LTC6957 OUT1 -> LMX2572 OSCin
            'C123', 'C124',                               # LMX2572 RFoutA -> ADCLK944 CLK
            'C203', 'C204', 'C303', 'C304',               # ADCLK944 Q0, Q2 -> flip-flop CLK
            'C130', 'C131',                               # LMX2572 RFoutB -> LMK1D1204 IN0
            'C135', 'C136', 'C137', 'C138',               # LMK1D1204 OUT0, OUT1 -> REFCLK, P2C_CLK
            'C101'}                                       # REF IN -> LTC6957 IN+  (the 3.75 GHz monitor jack is gone)

J = 'J1'
PAIRS = [
    # Lanes in: connector TXn to the flip-flop's D (through 100 nF)
    ('TX0_P J1.6 -> U201 D', (J, '6'), ('U201', r'^D_\d+$'), ('U201', r'^D_N_')),
    ('TX0_N J1.8 -> U201 D_N', (J, '8'), ('U201', r'^D_N_'), ('U201', r'^D_\d+$')),
    ('TX1_P J1.10 -> U301 D', (J, '10'), ('U301', r'^D_\d+$'), ('U301', r'^D_N_')),
    ('TX1_N J1.12 -> U301 D_N', (J, '12'), ('U301', r'^D_N_'), ('U301', r'^D_\d+$')),
    # Loopback: connector RXn back to the flip-flop's Q (100 nF, 22 ohm)
    ('RX0_P J1.5 <- U201 Q', (J, '5'), ('U201', r'^Q_\d+$'), ('U201', r'^Q_N_')),
    ('RX0_N J1.7 <- U201 Q_N', (J, '7'), ('U201', r'^Q_N_'), ('U201', r'^Q_\d+$')),
    ('RX1_P J1.9 <- U301 Q', (J, '9'), ('U301', r'^Q_\d+$'), ('U301', r'^Q_N_')),
    ('RX1_N J1.11 <- U301 Q_N', (J, '11'), ('U301', r'^Q_N_'), ('U301', r'^Q_\d+$')),
    # Transceiver references from the LMK1D1204 (OUT0 REFCLK, OUT1 P2C_CLK)
    ('REFCLK_P J1.13 <- U104 OUT0_P', (J, '13'), ('U104', r'^OUT0_P'), ('U104', r'^OUT0_N')),
    ('REFCLK_N J1.15 <- U104 OUT0_N', (J, '15'), ('U104', r'^OUT0_N'), ('U104', r'^OUT0_P')),
    ('P2C_CLK_P J1.33 <- U104 OUT1_P', (J, '33'), ('U104', r'^OUT1_P'), ('U104', r'^OUT1_N')),
    ('P2C_CLK_N J1.35 <- U104 OUT1_N', (J, '35'), ('U104', r'^OUT1_N'), ('U104', r'^OUT1_P')),
    # The reference: jack to the LTC6957 (single-ended, IN- AC-grounded), LTC6957 to the PLL
    ('REF IN J101 -> U101 IN+', ('J101', '1'), ('U101', r'^IN\+'), ('U101', r'^IN-')),
    ('U101 OUT1+ -> U102 OSCinP', ('U101', '11'), ('U102', r'^OSCinP'), ('U102', r'^OSCinM')),
    ('U101 OUT1- -> U102 OSCinM', ('U101', '10'), ('U102', r'^OSCinM'), ('U102', r'^OSCinP')),
    # Bit clock: LMX2572 RFoutA -> ADCLK944 -> both flip-flops (Q1 to the DNP monitor jack)
    ('U102 RFoutAP -> U103 CLK', ('U102', '23'), ('U103', r'^CLK_\d+$'), ('U103', r'^CLK_N_')),
    ('U102 RFoutAM -> U103 CLK_N', ('U102', '22'), ('U103', r'^CLK_N_'), ('U103', r'^CLK_\d+$')),
    ('U103 Q0 -> U201 CLK', ('U103', '15'), ('U201', r'^CLK_\d+$'), ('U201', r'^CLK_N_')),
    ('U103 Q0_N -> U201 CLK_N', ('U103', '14'), ('U201', r'^CLK_N_'), ('U201', r'^CLK_\d+$')),
    ('U103 Q2 -> U301 CLK', ('U103', '10'), ('U301', r'^CLK_\d+$'), ('U301', r'^CLK_N_')),
    ('U103 Q2_N -> U301 CLK_N', ('U103', '9'), ('U301', r'^CLK_N_'), ('U301', r'^CLK_\d+$')),
    # Transceiver reference: LMX2572 RFoutB (SYSREF mode) -> LMK1D1204 IN0
    ('U102 RFoutBP -> U104 IN0_P', ('U102', '19'), ('U104', r'^IN0_P'), ('U104', r'^IN0_N')),
    ('U102 RFoutBM -> U104 IN0_N', ('U102', '18'), ('U104', r'^IN0_N'), ('U104', r'^IN0_P')),
    # Flip-flop to balun (1 nF).  Since the 2026-11-22T12:25 regeneration the secondary is driven crossed on purpose,
    # the same on both channels, so the pair does not cross on the board: Q to pin 3 (Secondary), Q-bar to pin 5
    # (Secondary Dot); the output is taken from pin 1 (Primary Dot), pin 2 grounded (etc1-1-13.txt:21-25).  The dots
    # put V(1) - V(2) in phase with V(5) - V(3) = Q-bar - Q: the SMA carries the complement of D, while RXn (from Q)
    # still loops back D itself.
    ('U201 Q -> T201.3 Secondary', ('U201', '11'), ('T201', r'^Secondary_\d+$'), ('T201', r'^Secondary_Dot')),
    ('U201 Q_N -> T201.5 Secondary Dot', ('U201', '10'), ('T201', r'^Secondary_Dot'), ('T201', r'^Secondary_\d+$')),
    ('U301 Q -> T301.3 Secondary', ('U301', '11'), ('T301', r'^Secondary_\d+$'), ('T301', r'^Secondary_Dot')),
    ('U301 Q_N -> T301.5 Secondary Dot', ('U301', '10'), ('T301', r'^Secondary_Dot'), ('T301', r'^Secondary_\d+$')),
]
