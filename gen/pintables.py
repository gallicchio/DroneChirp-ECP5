"""Pin tables transcribed from the parts' data sheets, for drawing KiCad symbols and for the power-pin audit.

PINS maps a part key to dict(package=..., source=..., pins=[...], ...). Each pin is a dict:

    num       pin number as a string, as the package's pin figure numbers it; "EP" for the exposed pad
    name      the data sheet's pin name; an overbar is written as a trailing "_N", and a name the sheet itself
              spells with a trailing B or N is kept as spelled
    kind      power_in, power_out, ground, input, output, bidir, passive, nc or analog
    function  short description from the data sheet's pin table
    vmin/vmax recommended operating range in volts (power_in pins only)
    quote     the data sheet's own words for that range (power_in pins only)
    note      optional: sequencing, rules about driving the pin while unpowered, other limits

Part-level keys besides package/source/pins: part, lcsc, notes, and some part-specific extras (vdd_windows,
in_sel, variants, modes, vout_setting, i2c_addr, land_pattern, kicad_symbol_compare, footprint/symbol files...).
Every pin number was read from the data sheet's pin figure and its pin table, and the two were compared.
docs/research/PIN_TABLES.md is the readable version, with the cross-check and the open questions.

Transcribed 2026-11-22. Data sheets are in datasheets/ (gitignored; tools/*_datasheet.py fetch them again).
"""

KINDS = ("power_in", "power_out", "ground", "input", "output", "bidir", "passive", "nc", "analog")

PINS = {}

# LMX2572: LMX2572RHAR, LCSC C2665711
PINS['LMX2572'] = dict(
    part='LMX2572RHAR',
    lcsc='C2665711',
    package='VQFN-40 (TI RHA), 6.00 mm x 6.00 mm body, 0.5 mm pitch, exposed pad (DAP)',
    source=('datasheets/lmx2572.pdf, TI SNAS740B (October 2017, revised January 2019; identical to ti.com symlink '
            "on 2026-11-22); pin figure p.4 '5 Pin Configuration and Functions, RHA Package 40-Pin VQFN Top View'; "
            "pin table p.4-5 'Pin Functions'; abs max p.5 section 6.1; supply range p.6 section 6.5 Electrical "
            'Characteristics (6.3 ROC has no supply row); digital levels p.8; power-on programming p.21 7.5.1.1'),
    pins=[
        dict(num='1', name='CE', kind='input',
             function=('Chip enable. High impedance CMOS input. 1.8-V to 3.3-V logic. Active HIGH powers on the '
                       'device.'),
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='2', name='GND', kind='ground',
             function="VCO ground (pin table: GND 2, 4, 25, 31, 34, 39 'Ground  VCO ground')"),
        dict(num='3', name='VbiasVCO', kind='analog',
             function=('VCO bias (Bypass). Connect a 470-nF (X7R) decoupling capacitor to VCO ground as close to '
                       'this pin as possible.')),
        dict(num='4', name='GND', kind='ground',
             function="VCO ground (pin table: GND 2, 4, 25, 31, 34, 39 'Ground  VCO ground')"),
        dict(num='5', name='SYNC', kind='input',
             function=('Phase synchronization trigger. Configurable to accept CMOS input (1.8-V to 3.3-V logic) or '
                       'differential input.'),
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='6', name='GND', kind='ground',
             function="Digital ground (pin table: GND 6, 14, 40 'Ground  Digital ground')"),
        dict(num='7', name='VccDIG', kind='power_in',
             vmin=3.0,
             vmax=3.5,
             quote=('6.5 Electrical Characteristics (p.6), POWER SUPPLY: "VCC Supply voltage 3 3.3 3.5 V" (MIN 3, '
                    'TYP 3.3, MAX 3.5); table conditions "3.0 V ≤ VCC ≤ 3.5 V, –40°C ≤ TA ≤ 85°C". 6.3 Recommended '
                    'Operating Conditions (p.6) lists only TA and TJ, no supply range.'),
             function='Digital power supply. Connect a 0.1-µF decoupling capacitor to digital ground.',
             note=('Range is from the Electrical Characteristics, because the ROC table has no VCC row. All six '
                   'Vcc pins are one "VCC" in the sheet (same range). Abs max VCC -0.3 to 3.6 V (6.1, p.5). '
                   'Power-up: "Apply power to the device and ensure all the supply pins are at the proper levels" '
                   'before programming (7.5.1.1, p.21).')),
        dict(num='8', name='OSCinP', kind='input',
             function='Reference input clock (+). High impedance self-biasing pin. Requires AC-coupling.',
             note=('VOSCin single-ended 0.3-3.6 V, differential 0.15-1 V (6.5, p.6); fOSCin 5-250 MHz (OSC_2X=0). '
                   'The sheet says nothing about a reference applied while unpowered; the input is AC-coupled. A '
                   'valid reference must be present before programming (7.5.1.1 step 4).')),
        dict(num='9', name='OSCinM', kind='input',
             function='Reference input clock (–). High impedance self-biasing pin. Requires AC-coupling.'),
        dict(num='10', name='VregIN', kind='analog',
             function=('Input reference path regulator output (Bypass). Connect a 1-µF decoupling capacitor to RF '
                       'ground as close to this pin as possible.')),
        dict(num='11', name='VccCP', kind='power_in',
             vmin=3.0,
             vmax=3.5,
             quote=('6.5 Electrical Characteristics (p.6), POWER SUPPLY: "VCC Supply voltage 3 3.3 3.5 V" (MIN 3, '
                    'TYP 3.3, MAX 3.5); table conditions "3.0 V ≤ VCC ≤ 3.5 V, –40°C ≤ TA ≤ 85°C". 6.3 Recommended '
                    'Operating Conditions (p.6) lists only TA and TJ, no supply range.'),
             function='Supply for charge pump. Connect a 0.1-µF decoupling capacitor to charge pump ground.',
             note=('Range is from the Electrical Characteristics, because the ROC table has no VCC row. All six '
                   'Vcc pins are one "VCC" in the sheet (same range). Abs max VCC -0.3 to 3.6 V (6.1, p.5). '
                   'Power-up: "Apply power to the device and ensure all the supply pins are at the proper levels" '
                   'before programming (7.5.1.1, p.21).')),
        dict(num='12', name='CPout', kind='analog',
             function='Charge pump output (sheet I/O: Output). Place C1 of loop filter close to this pin.'),
        dict(num='13', name='GND', kind='ground',
             function="Charge pump ground (pin table: GND 13 'Ground  Charge pump ground')"),
        dict(num='14', name='GND', kind='ground',
             function="Digital ground (pin table: GND 6, 14, 40 'Ground  Digital ground')"),
        dict(num='15', name='VccMASH', kind='power_in',
             vmin=3.0,
             vmax=3.5,
             quote=('6.5 Electrical Characteristics (p.6), POWER SUPPLY: "VCC Supply voltage 3 3.3 3.5 V" (MIN 3, '
                    'TYP 3.3, MAX 3.5); table conditions "3.0 V ≤ VCC ≤ 3.5 V, –40°C ≤ TA ≤ 85°C". 6.3 Recommended '
                    'Operating Conditions (p.6) lists only TA and TJ, no supply range.'),
             function='Digital power supply. Connect a 1-µF decoupling capacitor to digital ground.',
             note=('Range is from the Electrical Characteristics, because the ROC table has no VCC row. All six '
                   'Vcc pins are one "VCC" in the sheet (same range). Abs max VCC -0.3 to 3.6 V (6.1, p.5). '
                   'Power-up: "Apply power to the device and ensure all the supply pins are at the proper levels" '
                   'before programming (7.5.1.1, p.21).')),
        dict(num='16', name='SCK', kind='input',
             function='SPI clock. High impedance CMOS input. 1.8-V to 3.3-V logic.',
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='17', name='SDI', kind='input',
             function='SPI data. High impedance CMOS input. 1.8-V to 3.3-V logic.',
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='18', name='RFoutBM', kind='output',
             function=('Differential output B (–). Low impedance output. Requires AC-coupling. Configurable '
                       'between RF output or SYSREF output.')),
        dict(num='19', name='RFoutBP', kind='output',
             function=('Differential output B (+). Low impedance output. Requires AC-coupling. Configurable '
                       'between RF output or SYSREF output.')),
        dict(num='20', name='MUXout', kind='output',
             function=('Multiplexed output pin. Configurable between lock detect and register readback (SPI '
                       'readback data out).'),
             note='VOH VCC-0.5 V min at -5 mA, VOL 0.5 V max at 5 mA (6.5, p.8): a 3.3 V-level output.'),
        dict(num='21', name='VccBUF', kind='power_in',
             vmin=3.0,
             vmax=3.5,
             quote=('6.5 Electrical Characteristics (p.6), POWER SUPPLY: "VCC Supply voltage 3 3.3 3.5 V" (MIN 3, '
                    'TYP 3.3, MAX 3.5); table conditions "3.0 V ≤ VCC ≤ 3.5 V, –40°C ≤ TA ≤ 85°C". 6.3 Recommended '
                    'Operating Conditions (p.6) lists only TA and TJ, no supply range.'),
             function='Supply for output buffers. Connect a 0.1-µF decoupling capacitor to RF ground.',
             note=('Range is from the Electrical Characteristics, because the ROC table has no VCC row. All six '
                   'Vcc pins are one "VCC" in the sheet (same range). Abs max VCC -0.3 to 3.6 V (6.1, p.5). '
                   'Power-up: "Apply power to the device and ensure all the supply pins are at the proper levels" '
                   'before programming (7.5.1.1, p.21).')),
        dict(num='22', name='RFoutAM', kind='output',
             function='Differential output A (–). Low impedance output. Requires AC-coupling.'),
        dict(num='23', name='RFoutAP', kind='output',
             function='Differential output A (+). Low impedance output. Requires AC-coupling.'),
        dict(num='24', name='CSB', kind='input',
             function='SPI latch. High impedance CMOS input. 1.8-V to 3.3-V logic.',
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='25', name='GND', kind='ground',
             function="VCO ground (pin table: GND 2, 4, 25, 31, 34, 39 'Ground  VCO ground')"),
        dict(num='26', name='VccVCO2', kind='power_in',
             vmin=3.0,
             vmax=3.5,
             quote=('6.5 Electrical Characteristics (p.6), POWER SUPPLY: "VCC Supply voltage 3 3.3 3.5 V" (MIN 3, '
                    'TYP 3.3, MAX 3.5); table conditions "3.0 V ≤ VCC ≤ 3.5 V, –40°C ≤ TA ≤ 85°C". 6.3 Recommended '
                    'Operating Conditions (p.6) lists only TA and TJ, no supply range.'),
             function='Supply for VCO. Connect a 1-µF decoupling capacitor to VCO ground.',
             note=('Range is from the Electrical Characteristics, because the ROC table has no VCC row. All six '
                   'Vcc pins are one "VCC" in the sheet (same range). Abs max VCC -0.3 to 3.6 V (6.1, p.5). '
                   'Power-up: "Apply power to the device and ensure all the supply pins are at the proper levels" '
                   'before programming (7.5.1.1, p.21).')),
        dict(num='27', name='VbiasVCO2', kind='analog',
             function='VCO bias (Bypass). Connect a 100-nF (X7R) decoupling capacitor to VCO ground.'),
        dict(num='28', name='SysRefReq', kind='input',
             function=('SYSREF request for JESD204B support. Configurable to accept CMOS input (1.8-V to 3.3-V '
                       'logic) or differential input.'),
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='29', name='VrefVCO2', kind='analog',
             function='VCO supply reference (Bypass). Connect a 10-µF decoupling capacitor to VCO ground.'),
        dict(num='30', name='RampClk', kind='input',
             function=('Ramp trigger in automatic ramping mode or ramp clock in manual ramping mode. High '
                       'impedance CMOS input. 1.8-V to 3.3-V logic.'),
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='31', name='GND', kind='ground',
             function="VCO ground (pin table: GND 2, 4, 25, 31, 34, 39 'Ground  VCO ground')"),
        dict(num='32', name='RampDir', kind='input',
             function=('Ramp trigger in automatic ramping mode or ramp segment selection in manual ramping mode. '
                       'High impedance CMOS input. 1.8-V to 3.3-V logic.'),
             note=('Abs max (6.1, p.5): "VIN Digital IO input voltage VCC + 0.3 V", so do not drive above 0.3 V '
                   'while the LMX2572 is unpowered. VIH 1.4 V min / VIL 0.4 V max (6.5 DIGITAL INTERFACE, p.8).')),
        dict(num='33', name='VbiasVARAC', kind='analog',
             function='VCO Varactor bias (Bypass). Connect a 10-µF decoupling capacitor to VCO ground.'),
        dict(num='34', name='GND', kind='ground',
             function="VCO ground (pin table: GND 2, 4, 25, 31, 34, 39 'Ground  VCO ground')"),
        dict(num='35', name='Vtune', kind='analog',
             function=('VCO tuning voltage input (sheet I/O: Input). Connect a 1.5-nF or more capacitor to VCO '
                       'ground. See External Loop Filter.')),
        dict(num='36', name='VrefVCO', kind='analog',
             function='VCO supply reference (Bypass). Connect a 10-µF decoupling capacitor to VCO ground.'),
        dict(num='37', name='VccVCO', kind='power_in',
             vmin=3.0,
             vmax=3.5,
             quote=('6.5 Electrical Characteristics (p.6), POWER SUPPLY: "VCC Supply voltage 3 3.3 3.5 V" (MIN 3, '
                    'TYP 3.3, MAX 3.5); table conditions "3.0 V ≤ VCC ≤ 3.5 V, –40°C ≤ TA ≤ 85°C". 6.3 Recommended '
                    'Operating Conditions (p.6) lists only TA and TJ, no supply range.'),
             function='Supply for VCO. Connect a 1-µF decoupling capacitor to VCO ground.',
             note=('Range is from the Electrical Characteristics, because the ROC table has no VCC row. All six '
                   'Vcc pins are one "VCC" in the sheet (same range). Abs max VCC -0.3 to 3.6 V (6.1, p.5). '
                   'Power-up: "Apply power to the device and ensure all the supply pins are at the proper levels" '
                   'before programming (7.5.1.1, p.21).')),
        dict(num='38', name='VregVCO', kind='analog',
             function='VCO regulator node (Bypass). Connect a 10-nF decoupling capacitor to VCO ground.'),
        dict(num='39', name='GND', kind='ground',
             function="VCO ground (pin table: GND 2, 4, 25, 31, 34, 39 'Ground  VCO ground')"),
        dict(num='40', name='GND', kind='ground',
             function="Digital ground (pin table: GND 6, 14, 40 'Ground  Digital ground')"),
        dict(num='EP', name='DAP', kind='ground', function="RF ground (pin table: DAP, Ground, 'RF ground')"),
    ],
    notes=[
        ('Supply range 3.0-3.5 V comes from 6.5 Electrical Characteristics (p.6); 6.3 Recommended Operating '
         'Conditions gives only TA -40..85 C and TJ 125 C. Abs max VCC -0.3..3.6 V.'),
        ("7.5.1.1 Programming Sequence (p.21): '1. Apply power to the device and ensure all the supply pins are at "
         'the proper levels. 2. If CE is low, pull it high. 3. Wait 500 us for the internal LDOs to become stable. '
         '4. Ensure that a valid reference clock is applied to the OSCin pins. 5. Program register R0 with RESET = '
         "1 ... 6. Program in sequence registers R125, R124, R123, ..., R1 and then R0.'"),
        ("7.3.1 (p.15): 'As the OSCin signal is used as a clock for the VCO calibration, a proper reference signal "
         "must be applied at the OSCin pin at the time of programming FCAL_EN.'"),
        ("7.3.10 Powerdown (p.18): 'The LMX2572 can be powered up and down using the CE pin or the POWERDOWN bit. "
         "All registers are preserved in memory while the device is powered down.' Wake-up time after CE high: "
         '8.1.12 (p.75), set by LDO_DLY.'),
        ("6.1 Abs max: 'VIN Digital IO input voltage VCC + 0.3 V' -> logic inputs (CE, CSB, SCK, SDI, SYNC, "
         'SysRefReq, RampClk, RampDir) must not be driven high while VCC is off. No statement found about OSCin '
         'with VCC off.'),
        ("9 Power Supply Recommendations (p.79): 'TI recommends placing a 100-nF capacitor close to each of the "
         "power supply pins.' (pin table gives per-pin values: 0.1 uF VccDIG/VccCP/VccBUF, 1 uF "
         'VccMASH/VccVCO/VccVCO2).'),
        ('Bypass pins (kind analog) and the capacitor the pin table asks for: VbiasVCO 470 nF X7R, VregIN 1 uF, '
         'VbiasVCO2 100 nF X7R, VrefVCO2 10 uF, VbiasVARAC 10 uF, VrefVCO 10 uF, VregVCO 10 nF; Vtune >= 1.5 nF.'),
        ('Ground groups (pin table): VCO ground 2, 4, 25, 31, 34, 39; digital ground 6, 14, 40; charge-pump ground '
         '13; DAP = RF ground.'),
        ("Pin names are TI's mixed case (VccDIG, OSCinP, SysRefReq, RampClk ...). OSCinM/RFoutAM/RFoutBM are the "
         "(-) legs; 'M' is TI's spelling, not an overbar."),
    ],
)

# NB7V52M: NB7V52MMNHTBG, LCSC C603398
PINS['NB7V52M'] = dict(
    part='NB7V52MMNHTBG',
    lcsc='C603398',
    package='QFN-16 3x3 mm, 0.5 mm pitch, exposed pad (onsemi CASE 485G, 98AON04795D Issue G)',
    source=("datasheets/nb7v52m.pdf, onsemi NB7V52M/D Rev. 5 (October 2023); pin figure p.2 Figure 2 'Pin "
            "Configuration (Top View)'; pin table p.2 Table 1 'Pin Description'; supply range p.1 Features and p.4 "
            'Table 4 / p.5 Table 5 headings (the sheet has no Recommended Operating Conditions table)'),
    pins=[
        dict(num='1', name='VTD', kind='analog', function='Internal 50 ohm termination pin for D'),
        dict(num='2', name='D', kind='input', function='Noninverted differential data input (LVPECL, CML, LVDS)'),
        dict(num='3', name='D_N', kind='input', function='Inverted differential data input (LVPECL, CML, LVDS)'),
        dict(num='4', name='VTD_N', kind='analog', function='Internal 50 ohm termination pin for D_N'),
        dict(num='5', name='VTCLK', kind='analog', function='Internal 50 ohm termination pin for CLK'),
        dict(num='6', name='CLK', kind='input', function='Noninverted differential clock input (LVPECL, CML, LVDS)'),
        dict(num='7', name='CLK_N', kind='input', function='Inverted differential clock input (LVPECL, CML, LVDS)'),
        dict(num='8', name='VTCLK_N', kind='analog', function='Internal 50 ohm termination pin for CLK_N'),
        dict(num='9', name='VEE', kind='ground',
             function="Negative supply voltage (0 V in this design: 'VCC = 1.71 V to 2.625 V with VEE = 0 V')",
             note=("Table 1 Note 2: 'All VCC and VEE pins must be externally connected to a power supply for "
                   "proper operation.'")),
        dict(num='10', name='Q_N', kind='output',
             function='Inverted differential CML output (internal 50 ohm to VCC; load 50 ohm to VCC)'),
        dict(num='11', name='Q', kind='output',
             function='Noninverted differential CML output (internal 50 ohm to VCC; load 50 ohm to VCC)'),
        dict(num='12', name='VCC', kind='power_in',
             vmin=1.71,
             vmax=2.625,
             quote=('p.1 Features: "Operating Range: VCC = 1.71 V to 2.625 V with VEE = 0 V"; p.4 Table 4 heading: '
                    '"DC CHARACTERISTICS, Multi-Level Inputs VCC = 1.71 V to 2.625 V, VEE = 0 V, TA = -40 C to +85 '
                    'C"'),
             function='Positive supply voltage',
             note=('No ROC table; range is the characterised range. Abs max (Table 3): VCC 3.0 V; VIO -0.5 to VCC '
                   '+ 0.5 V, so no input may be driven above 0.5 V while VCC is off. Table 1 Note 2: all VCC and '
                   'VEE pins must be connected. No sequencing rule stated.')),
        dict(num='13', name='VTR', kind='analog', function='Internal 50 ohm termination pin for R'),
        dict(num='14', name='R', kind='input',
             function='Noninverted asynchronous differential reset input (LVPECL, CML, LVDS); R high forces Q low'),
        dict(num='15', name='R_N', kind='input',
             function='Inverted asynchronous differential reset input (LVPECL, CML, LVDS)'),
        dict(num='16', name='VTR_N', kind='analog', function='Internal 50 ohm termination pin for R_N'),
        dict(num='EP', name='EP', kind='ground',
             function=("Exposed pad: 'electrically connected to the die, and must be electrically and thermally "
                       "connected to VEE on the PC board'")),
    ],
    notes=[
        ('Truth table (p.2 Table 1 INPUT/OUTPUT SELECT): R=H -> Q=L regardless of D/CLK; R=L: Q takes D on CLK '
         'LOW-to-HIGH transition.'),
        ('p.2 Note 1: with the VTx pins tied to a common termination voltage or left open and no signal on '
         "CLK/CLK_N, 'the device will be susceptible to self-oscillation.'"),
        ('Abs max (p.3 Table 3): VINPP |CLK - CLK_N|, |D - D_N|, |R - R_N| 1.89 V; IIN through RTIN +/-40 mA; IOUT '
         'through RTOUT 34 mA continuous, 40 mA surge.'),
        ('Input levels (Table 4): VIHD 1100 mV to VCC, VILD VEE to VCC - 100 mV, VID 100-1200 mV, VCMR 1050 mV to '
         'VCC - 50 mV; Vth (single-ended) 1000 mV to VCC - 100 mV. These apply to R/R_N too (Table 4 heading '
         "'DIFFERENTIAL D/D, CLK/CLK, R/R INPUTS')."),
        ("Overbars: the figure overbars all of 'VTCLK' on pin 8; Table 1 overbars only 'CLK' in 'VTCLK'. Same pin, "
         'written VTCLK_N here.'),
    ],
)

# ADCLK944: ADCLK944BCPZ-R7, LCSC C514318
PINS['ADCLK944'] = dict(
    part='ADCLK944BCPZ-R7',
    lcsc='C514318',
    package='LFCSP_WQ-16 3x3 mm (ADI CP-16-18), 0.5 mm pitch, exposed pad 1.50 mm sq nom',
    source=("datasheets/adclk944.pdf, ADI ADCLK944 data sheet Rev. 0 (3/10); pin figure p.6 Figure 2 'Pin "
            "Configuration'; pin table p.6 Table 6 'Pin Function Descriptions'; supply range p.4 Table 3 'POWER'"),
    pins=[
        dict(num='1', name='CLK', kind='input', function='Differential input (positive)'),
        dict(num='2', name='VT', kind='analog',
             function='Center tap of the 100 ohm on-chip input resistor across CLK and CLK_N'),
        dict(num='3', name='VREF', kind='analog',
             function=('Reference voltage output for biasing ac-coupled CLK/CLK_N inputs; (VCC + 1)/2 typ, 250 '
                       'ohm, +/-500 uA (Table 1)')),
        dict(num='4', name='CLK_N', kind='input', function='Differential input (negative)'),
        dict(num='5', name='VEE', kind='ground', function='Negative supply pin (ground for LVPECL operation)'),
        dict(num='6', name='Q3_N', kind='output', function='Differential LVPECL output 3, inverted'),
        dict(num='7', name='Q3', kind='output', function='Differential LVPECL output 3'),
        dict(num='8', name='VCC', kind='power_in',
             vmin=2.375,
             vmax=3.63,
             quote=('p.4 Table 3 POWER: "Supply Voltage Requirement VCC - VEE 2.375 3.63 V 3.3 V + 10% to 2.5 V - '
                    '5%"; p.3: "Minimum and maximum values are given for the full VCC - VEE = 3.3 V + 10% to 2.5 V '
                    '- 5%"'),
             function='Positive supply pin',
             note=("Range is VCC - VEE with VEE = 0 V (LVPECL use: 'bias VCC to the positive supply and VEE to "
                   "ground'). Abs max (p.5 Table 4): VCC - VEE 6.0 V; CLK, CLK_N VEE - 0.5 V to VCC + 0.5 V; "
                   'output pins VCC + 0.5 V; VREF VCC to VEE. So CLK/CLK_N must not be driven above 0.5 V while '
                   'VCC is off. No sequencing rule stated. p.11: 1 uF bulk within several inches of each VCC pin '
                   'plus multiple 0.001 uF as close as possible to each VCC pin.')),
        dict(num='9', name='Q2_N', kind='output', function='Differential LVPECL output 2, inverted'),
        dict(num='10', name='Q2', kind='output', function='Differential LVPECL output 2'),
        dict(num='11', name='Q1_N', kind='output', function='Differential LVPECL output 1, inverted'),
        dict(num='12', name='Q1', kind='output', function='Differential LVPECL output 1'),
        dict(num='13', name='VCC', kind='power_in',
             vmin=2.375,
             vmax=3.63,
             quote=('p.4 Table 3 POWER: "Supply Voltage Requirement VCC - VEE 2.375 3.63 V 3.3 V + 10% to 2.5 V - '
                    '5%"; p.3: "Minimum and maximum values are given for the full VCC - VEE = 3.3 V + 10% to 2.5 V '
                    '- 5%"'),
             function='Positive supply pin',
             note=("Range is VCC - VEE with VEE = 0 V (LVPECL use: 'bias VCC to the positive supply and VEE to "
                   "ground'). Abs max (p.5 Table 4): VCC - VEE 6.0 V; CLK, CLK_N VEE - 0.5 V to VCC + 0.5 V; "
                   'output pins VCC + 0.5 V; VREF VCC to VEE. So CLK/CLK_N must not be driven above 0.5 V while '
                   'VCC is off. No sequencing rule stated. p.11: 1 uF bulk within several inches of each VCC pin '
                   'plus multiple 0.001 uF as close as possible to each VCC pin.')),
        dict(num='14', name='Q0_N', kind='output', function='Differential LVPECL output 0, inverted'),
        dict(num='15', name='Q0', kind='output', function='Differential LVPECL output 0'),
        dict(num='16', name='VEE', kind='ground', function='Negative supply pin (ground for LVPECL operation)'),
        dict(num='EP', name='EPAD', kind='ground',
             function=("Exposed pad: 'The exposed pad must be connected to VEE.' (Table 6, Figure 2 note); "
                       'electrical and thermal connection (p.11)')),
    ],
    notes=[
        ("Outputs: LVPECL, 'designed to directly drive 800 mV each side into 50 ohm terminated to VCC - 2 V' "
         '(p.1). VOH VCC - 1.26 to VCC - 0.76 V, VOL VCC - 1.99 to VCC - 1.54 V, load 50 ohm to VCC - 2.0 V (Table '
         '1). Abs max output current 35 mA.'),
        ('Inputs (Table 1): VICM VEE + 1.35 V to VCC - 0.1 V; VID 0.4 to 3.4 V p-p; 100 ohm differential, 50 kohm '
         'common mode with VT open. Abs max CLK to CLK_N +/-1.8 V; VT to CLK/CLK_N +/-2 V; CLK/CLK_N to VT current '
         '+/-40 mA.'),
        ('Input connection options (p.11 Figures 18-21): VT to VCC for CML, VT to VCC - 2 V for PECL, VT to VREF '
         'for ac-coupled differential inputs (e.g. LVDS).'),
        'The copy ADI serves as adclk944.pdf (fetched 2026-11-22) is Rev. 0 (3/10).',
    ],
)

# LTC6957_2: LTC6957IMS-2#TRPBF (LTC6957IMS-2), LCSC C689886
PINS['LTC6957_2'] = dict(
    part='LTC6957IMS-2#TRPBF (LTC6957IMS-2)',
    lcsc='C689886',
    package='MSOP-12 (ADI/LTC MS12, DWG 05-08-1668 Rev A), 0.65 mm pitch, no exposed pad',
    source=("datasheets/6957fb.pdf, LTC6957-1/-2/-3/-4 data sheet Rev B (12/17), 'Lit. 6957fb'; pin figure p.2 "
            "'PIN CONFIGURATION' (MS PACKAGE, LTC6957-1, LTC6957-2); pin descriptions p.16 'PIN FUNCTIONS'; supply "
            "range p.6 'ELECTRICAL CHARACTERISTICS LTC6957-2' Power section"),
    pins=[
        dict(num='1', name='FILTA', kind='input',
             function='Input bandwidth limiting control, CMOS logic input (with FILTB sets 1200/500/160/50 MHz)'),
        dict(num='2', name='V+', kind='power_in',
             vmin=3.15,
             vmax=3.45,
             quote=('p.6 ELECTRICAL CHARACTERISTICS LTC6957-2: "V+ V+ Operating Supply Voltage Range 3.15 3.3 3.45 '
                    'V"; p.16 PIN FUNCTIONS: "V+ (Pin 2): Supply Voltage (3.15V to 3.45V)"; p.28: "The LTC6957-2 '
                    'has a single supply that should be within the 3.15V to 3.45V range."'),
             function=("Supply voltage; 'must be kept free from noise and ripple. It should be bypassed directly "
                       "to GND (Pin 5) with a 0.1uF capacitor.'"),
             note=("Abs max V+ to GND 3.6 V. p.2 Note 2: IN+, IN-, FILTA, FILTB, SD1, SD2 'are protected by "
                   'steering diodes to either supply. If the inputs go beyond either supply rail, the input '
                   "current should be limited to less than 10mA.' So a signal on IN+/IN- with V+ off must be "
                   'current-limited to <10 mA. No sequencing rule for the -2 (single supply).')),
        dict(num='3', name='IN+', kind='input',
             function=('Input signal pin (differential, or single-ended): sine wave, CML, LVPECL, TTL or CMOS; '
                       'self-biased 1.8-2.3 V')),
        dict(num='4', name='IN-', kind='input',
             function=("Input signal pin (differential pair with IN+); in single-ended use 'A capacitor to "
                       "ground/return is imperative on the unused input'")),
        dict(num='5', name='GND', kind='ground',
             function='Ground; low-inductance ground plane, direct path to the V+ bypass capacitor'),
        dict(num='6', name='FILTB', kind='input',
             function=('Input bandwidth limiting control, CMOS logic input (Note 2: if pushing current into FILTB, '
                       'pin 6 voltage must be limited to 4 V)')),
        dict(num='7', name='SD2', kind='input',
             function=('Output enable control for OUT2, CMOS logic input; SD2 = H disables OUT2 (both SD high = '
                       'low-power shutdown)')),
        dict(num='8', name='OUT2+', kind='output',
             function="LVDS output 2, positive ('Mostly TIA/EIA-644-A Compliant')"),
        dict(num='9', name='OUT2-', kind='output', function='LVDS output 2, negative'),
        dict(num='10', name='OUT1-', kind='output', function='LVDS output 1, negative'),
        dict(num='11', name='OUT1+', kind='output',
             function="LVDS output 1, positive ('Mostly TIA/EIA-644-A Compliant')"),
        dict(num='12', name='SD1', kind='input',
             function='Output enable control for OUT1, CMOS logic input; SD1 = H disables OUT1'),
    ],
    variants={
        'LTC6957-1': ("Same pinout as -2 (pins 8-11 OUT2+, OUT2-, OUT1-, OUT1+) but LVPECL outputs, 'typically "
                      "terminated by 50 ohm connected to a supply 2V below the V+ supply'."),
        'LTC6957-2': 'LVDS outputs on pins 8-11 (this part).',
        'LTC6957-3': ('Pins 8-11 differ: 8 GNDOUT (output logic ground), 9 OUT2 (CMOS), 10 OUT1 (CMOS), 11 VDD '
                      '(output supply 2.4-3.45 V, must be <= V+). In-phase CMOS outputs.'),
        'LTC6957-4': 'Same pinout as -3; complementary CMOS outputs.',
        'DD (DFN-12 3x3) package': "Same pin numbers 1-12 plus exposed pad pin 13 = GND, 'MUST BE SOLDERED TO PCB'.",
    },
    notes=[
        'Logic inputs FILTA, FILTB, SD1, SD2 (p.6): VIH >= V+ - 0.4 V, VIL <= 0.4 V, input current +/-10 uA max.',
        ("Bandwidth (p.6): FILTB=L,FILTA=L 1200 MHz; L,H 500 MHz; H,L 160 MHz; H,H 50 MHz. p.16: 'For slow slewing "
         "signals substantially lower phase noise is achieved by using this feature.'"),
        ("Shutdown (p.28): 'The LTC6957-2 outputs are not guaranteed to comply with the standard for any length of "
         'time after the rising edge of SD1/SD2, nor for any time before sufficient tWAKEUP/tENABLE subsequent to '
         'the falling edge of SD1/SD2 ... The LTC6957-2 shutdown capability should be used as a slow, power-saving '
         "on/off control, not a logic gating/enable control.' The disabled output state is not specified."),
        ('Supply current (p.6): both outputs on 38 mA typ / 45 mA max; both off 0.7 / 1.2 mA. tENABLE 300 ns, '
         'tWAKEUP 400 ns.'),
        ('LVDS outputs (p.6): VOD 250-450 mV into 110 ohm differential, VOS 1.125-1.375 V. p.28: tr/tf are not '
         '644-A compliant; 2.7 pF across the outputs makes them compliant.'),
        'Input (p.6): fIN up to 300 MHz, 0.2-2 V p-p single-ended or differential, RIN 2 kohm differential typ.',
        'LCSC C689886 = LTC6957IMS-2#TRPBF, MSOP-12-0.65mm (JLCPCB parts API, 2026-11-22).',
    ],
)

# LMK1D1204: LMK1D1204RGTR, LCSC C2985730
PINS['LMK1D1204'] = dict(
    part='LMK1D1204RGTR',
    lcsc='C2985730',
    package='VQFN-16 3x3 mm (TI RGT), 0.5 mm pitch, thermal pad (DAP)',
    source=('datasheets/lmk1d1204.pdf, TI SNAS815C (December 2020, revised February 2026); pin figure p.6 Figure '
            "5-1 'LMK1D1204: RGT Package 16-Pin VQFN Top View'; pin table p.6-7 Table 5-1 'Pin Functions'; ranges "
            "p.8 6.3 'Recommended Operating Conditions'; IN_SEL p.17 Table 8-1 'Input Selection Table'"),
    pins=[
        dict(num='1', name='GND', kind='ground', function='Ground'),
        dict(num='2', name='IN_SEL', kind='input',
             function=('Input select, three-state: 0 = IN0, 1 = IN1, Open = input buffers disabled and outputs '
                       'static logic low (Table 8-1). Internal 500 kohm pull-up and 320 kohm pull-down. This is '
                       "the part's only enable.")),
        dict(num='3', name='IN1_P', kind='input',
             function='Secondary differential (or single-ended) clock input, positive'),
        dict(num='4', name='IN1_N', kind='input',
             function='Secondary differential (or single-ended) clock input, negative'),
        dict(num='5', name='VDD', kind='power_in',
             vmin=3.135,
             vmax=3.465,
             quote=('p.8 6.3 Recommended Operating Conditions: "VDD Core supply voltage 3.3V supply 3.135 3.3 '
                    '3.465 / 2.5V supply 2.375 2.5 2.625 / 1.8V supply 1.71 1.8 1.89 V"'),
             function='Device power supply (1.8 V or 2.5 V or 3.3 V)',
             note=('vmin/vmax are the 3.3 V window (the plan feeds it from 3V3_RF); the sheet allows three '
                   'separate windows, listed in vdd_windows; voltages between windows (e.g. 2.0 V, 3.0 V) are not '
                   "allowed. ROC: 'Supply voltage ramp: Requires monotonic ramp (10-90% of VDD) 0.1 min, 20 max "
                   "ms'. p.16 8.3.1: fail-safe inputs 'allow the user to drive the device inputs before VDD is "
                   "applied without damaging the device'. Abs max VIN -0.3 to 3.6 V, VO -0.3 to VDD + 0.3 V.")),
        dict(num='6', name='IN0_P', kind='input',
             function='Primary differential (or single-ended) clock input, positive'),
        dict(num='7', name='IN0_N', kind='input',
             function='Primary differential (or single-ended) clock input, negative'),
        dict(num='8', name='VAC_REF0', kind='analog',
             function=("Bias voltage output for capacitive-coupled inputs; 'If used, TI recommends using a 0.1uF "
                       "capacitor to GND on this pin.'")),
        dict(num='9', name='OUT0_P', kind='output', function='Differential LVDS output pair 0, positive'),
        dict(num='10', name='OUT0_N', kind='output', function='Differential LVDS output pair 0, negative'),
        dict(num='11', name='OUT1_P', kind='output', function='Differential LVDS output pair 1, positive'),
        dict(num='12', name='OUT1_N', kind='output', function='Differential LVDS output pair 1, negative'),
        dict(num='13', name='OUT2_P', kind='output', function='Differential LVDS output pair 2, positive'),
        dict(num='14', name='OUT2_N', kind='output', function='Differential LVDS output pair 2, negative'),
        dict(num='15', name='OUT3_P', kind='output', function='Differential LVDS output pair 3, positive'),
        dict(num='16', name='OUT3_N', kind='output', function='Differential LVDS output pair 3, negative'),
        dict(num='EP', name='DAP', kind='ground',
             function="Die attach pad: 'Connect to the PCB ground plane for heat dissipation.'"),
    ],
    vdd_windows=[(3.135, 3.465), (2.375, 2.625), (1.71, 1.89)],
    in_sel=dict(
        table=('p.17 Table 8-1 Input Selection Table: "IN_SEL 0 -> IN0_P, IN0_N; 1 -> IN1_P, IN1_N; Open -> None '
               '(1)"; note (1): "The input buffers are disabled and the outputs are static logic low."'),
        levels=('p.9 6.5 Electrical Characteristics: "VIH Input high voltage 0.7 x VCC min, VCC + 0.3 max"; "VIL '
                'Input low voltage -0.3 min, 0.3 x VCC max"; "VdI3 3-state input Open 0.4 x VCC" (typ); '
                '"Rpull-up(EN) 500 kohm", "Rpull-down(EN) 320 kohm"; IIH 30 uA max, IIL -30 uA min.'),
        disabled_output='static logic low (not high-Z)',
    ),
    notes=[
        ("There is no EN pin on the 16-pin LMK1D1204. p.1 Description: 'The IN_SEL pin selects the input which is "
         "routed to the outputs. If this pin is left open, the pin disables the outputs (logic low).' Table 4-1 "
         "calls this 'Global output enable control through pin control'. Disabled outputs are static logic low, "
         'not high-Z.'),
        ('The sheet defines IN_SEL only as 0, 1 or Open; it does not say whether a high-impedance MCU pin counts '
         'as Open (the open level is set by the 500k/320k divider, 0.4 x VCC typ).'),
        ('Unused inputs may be left floating (p.17 8.4); unused outputs: 100 ohm differential termination '
         "recommended, unterminated 'also okay' (p.17 8.4.1)."),
        'Differential input: up to 2 GHz, 0.3-2.4 V p-p differential. LVCMOS input: DC-250 MHz.',
        'Power (p.22 9.3): one 0.1 uF bypass per supply pin; ferrite bead recommended but not required.',
    ],
)

# LTC5582: LTC5582IDD#TRPBF (LTC5582IDD), LCSC C688692
PINS['LTC5582'] = dict(
    part='LTC5582IDD#TRPBF (LTC5582IDD)',
    lcsc='C688692',
    package=('DFN-10 3x3 mm (ADI/LTC DD, DWG 05-08-1699 Rev C), 0.5 mm pitch, exposed pad 1.65 x 2.38 mm (numbered '
             'pin 11 in the data sheet)'),
    source=("datasheets/ltc5582.pdf, LTC5582 data sheet Rev. D (3/24); pin figure p.2 'PIN CONFIGURATION' (DD "
            "PACKAGE); pin descriptions p.9 'PIN FUNCTIONS'; supply range p.3 'ELECTRICAL CHARACTERISTICS' Power "
            'Supply section (the sheet has no Recommended Operating Conditions table); EN rules p.15'),
    pins=[
        dict(num='1', name='VCC', kind='power_in',
             vmin=3.1,
             vmax=3.5,
             quote='p.3 ELECTRICAL CHARACTERISTICS, Power Supply: "Supply Voltage 3.1 3.3 3.5 V"',
             function=("Power supply pin; 41.6 mA typ; 'should be externally bypassed with 1nF and 1uF chip "
                       "capacitors.'"),
             note=("Abs max supply 3.8 V. p.15 'Supply Voltage Ramping': 'A supply voltage ramp time of greater "
                   'than 1ms is recommended. In case this voltage ramp time is not controllable, a small (i.e., '
                   "1.5 ohm) series resistor should be inserted in-between VCC Pin and the supply voltage source'. "
                   'See EN (pin 9): no voltage on EN before VCC.')),
        dict(num='2', name='IN+', kind='input',
             function=("Differential RF input; internally biased to 1.585 V, 'should be DC blocked externally'; "
                       '400 ohm differential, 200 ohm to DEC. Either input may be driven single-ended with the '
                       'other AC-coupled to ground.')),
        dict(num='3', name='DEC', kind='analog',
             function=('Input common-mode decoupling pin, internally 1.585 V with on-chip 50 pF to ground; may '
                       'float, go to an external balun center tap, or be AC-decoupled to ground')),
        dict(num='4', name='IN-', kind='input',
             function='Differential RF input (pair with IN+); DC block externally'),
        dict(num='5', name='GND', kind='ground',
             function='Circuit ground return for the entire IC; must be soldered to the PCB ground plane'),
        dict(num='6', name='OUT', kind='output',
             function=('DC output (RMS detector voltage); internal 100 ohm series resistance; 0.69 V with no RF '
                       '(p.3); +/-5 mA max')),
        dict(num='7', name='RT2', kind='analog',
             function='Optional 2nd-order output temperature compensation; ground to disable, or resistor to ground'),
        dict(num='8', name='RT1', kind='analog',
             function='Optional 1st-order output temperature compensation; ground to disable, or resistor to ground'),
        dict(num='9', name='EN', kind='input',
             function=('Enable: above 1 V = on, below 0.4 V = shut down; may be tied to VCC; ~100-125 uA input '
                       'current at 3.3 V'),
             note=("p.9: 'at no time should the Enable pin voltage be allowed to exceed VCC by more than 0.3V.' "
                   "p.15: 'Under no circumstances should voltage be applied to the EN Pin before the supply "
                   "voltage is applied to the VCC pin. If this occurs, damage to the IC may result.' Abs max EN "
                   '-0.3 V to VCC + 0.3 V. EN has internal 52k/52k resistors (p.15 Figure 13).')),
        dict(num='10', name='FLTR', kind='analog',
             function=("External filter capacitor C3 connection; 'A minimum of 8nF capacitance is required for "
                       "stable AC average power measurement. This capacitor should be connected to VCC.'")),
        dict(num='EP', name='GND', kind='ground',
             function=("Exposed pad, numbered pin 11 in the figure: 'EXPOSED PAD (PIN 11) IS GND, MUST BE SOLDERED "
                       "TO PCB'")),
    ],
    notes=[
        ("The exposed pad is pin 11 in the figure; it is written 'EP' here. A footprint that numbers it '11' must "
         'map it to this entry.'),
        ('EN sequencing is a hard rule: EN must never be above VCC + 0.3 V, including while VCC is off. If EN is '
         "driven from the MCU rather than tied to VCC, the MCU must hold it low until this part's VCC is up."),
        'Abs max RF input: 18 dBm single-ended, 24 dBm differential (50 ohm).',
        ('p.3 EC conditions: VCC = 3.3 V, EN = 3.3 V. Input 40 MHz to 10 GHz; -57 to 2 dBm range at 450 MHz; slope '
         '29.5 mV/dB typ.'),
        'Grades: I-grade (LTC5582IDD) case temperature -40 to 105 C.',
    ],
)

# PE43711: PE43711B-Z, LCSC C470929
PINS['PE43711'] = dict(
    part='PE43711B-Z',
    lcsc='C470929',
    package='QFN-24, 4 x 4 x 0.85 mm, 0.50 mm pitch, exposed ground pad 2.70 x 2.70 mm (Figure 36)',
    source=('datasheets/pe43711.pdf, pSemi PE43711 Product Specification DOC-84940-8.01 (10/2026); pin figure p.24 '
            "Figure 35 'Pin configuration, top view'; pin table p.24 Table 9 'Pin descriptions'; ranges p.3 Table "
            "2 'Recommended operating conditions'; abs max p.2 Table 1; modes p.8 'Programming options', p.9 "
            "'Power-up control settings'; truth tables p.6 Tables 4-5; latch/clock p.10 Table 6; package p.25 Fig "
            '36'),
    pins=[
        dict(num='1', name='C0.25', kind='input',
             function="Attenuation control bit, 0.25 dB (Table 9 name 'C0.25 (D0)'; parallel bit D0)",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='2', name='VDD', kind='power_in',
             vmin=2.3,
             vmax=5.5,
             quote='Table 2 Recommended operating conditions (p.3): "Supply voltage, VDD 2.3 – 5.5 V"',
             function='Supply voltage',
             note=('Abs max VDD -0.3 to 5.5 V (Table 1, p.2). IDD 150 µA typ, 200 µA max (Table 2). Digital inputs '
                   'are rated to 3.6 V max regardless of VDD. Power-up behaviour: see notes / modes.power_up.')),
        dict(num='3', name='P_N/S', kind='input',
             function=('Serial/parallel mode select (printed P̅/S: overbar on P only). Low = parallel, high = '
                       'serial (p.8).'),
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off.')),
        dict(num='4', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='5', name='RF1', kind='analog',
             function=("RF1 port (RF input). Table 9 note 2: 'RF pins 5 and 14 must be at 0 VDC. These RF pins do "
                       "not require DC blocking capacitors for proper operation if the 0 VDC requirement is met.'")),
        dict(num='6', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='7', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='8', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='9', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='10', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='11', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='12', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='13', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='14', name='RF2', kind='analog',
             function='RF2 port (RF output). Must be at 0 VDC (Table 9 note 2). Device is bidirectional.'),
        dict(num='15', name='GND', kind='ground', function="Ground (Table 9: '4, 6–13, 15  GND  Ground')"),
        dict(num='16', name='LE', kind='input',
             function='Serial interface Latch Enable input',
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. LE also latches (or, held '
                   'high, makes transparent) the parallel inputs.')),
        dict(num='17', name='CLK', kind='input',
             function='Serial interface Clock input',
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off.')),
        dict(num='18', name='SI', kind='input',
             function='Serial interface Data input',
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off.')),
        dict(num='19', name='C16', kind='input',
             function="Parallel control bit, 16 dB (Table 9 name 'C16 (D6)')",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='20', name='C8', kind='input',
             function="Parallel control bit, 8 dB (Table 9 name 'C8 (D5)')",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='21', name='C4', kind='input',
             function="Parallel control bit, 4 dB (Table 9 name 'C4 (D4)')",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='22', name='C2', kind='input',
             function="Parallel control bit, 2 dB (Table 9 name 'C2 (D3)')",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='23', name='C1', kind='input',
             function="Parallel control bit, 1 dB (Table 9 name 'C1 (D2)')",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='24', name='C0.5', kind='input',
             function="Parallel control bit, 0.5 dB (Table 9 name 'C0.5 (D1)')",
             note=('Table 2 ROC (p.3): "Digital input high 1.17 – 3.6 V", "Digital input low -0.3 – 0.6 V", '
                   '"Digital input current – – 17.5 µA"; Table 1 abs max "Digital input voltage -0.3 3.6 V". The '
                   'sheet states no rule about driving control pins while VDD is off. Table 9 note 1: "Ground '
                   'C0.25, C0.5, C1, C2, C4, C8, and C16 if not in use." p.8: "When using the DSA in serial mode, '
                   'ground all parallel control inputs."')),
        dict(num='EP', name='GND', kind='ground',
             function="Exposed pad. Ground for proper operation (Table 9 'Pad  GND')."),
    ],
    modes=dict(
        mode_select=('p.8 "Parallel and serial selection": "P̅/S = low selects the parallel interface." "P̅/S = '
                     'high selects the serial interface."'),
        power_up_state_pins=('None. The PE43711 has no PUP1/PUP2 pins (Table 9 lists all 24 pins + pad). Power-up '
                             'state is fixed except in direct parallel mode, see power_up.'),
        power_up=('p.9 "Power-up control settings": "The PE43711 always initializes to the maximum attenuation '
                  'setting (31.75 dB) on power-up for both serial and latched parallel modes of operation and '
                  'remains in this setting until you latch in the next programming word. In direct parallel mode, '
                  'the DSA can be preset to any state within the 31.75 dB range by presetting the parallel control '
                  'pins before power-up. In this mode, there is a 400-µs delay between the time the DSA is '
                  'powered-up and the time the preferred state is set. During this power-up delay, the device '
                  'attenuates to the maximum attenuation setting (31.75 dB) before defaulting to your defined '
                  'state. If the control pins are left floating in this mode during power-up, the device defaults '
                  'to the minimum attenuation setting (the insertion loss state)."'),
        power_up_mode_sequencing=('p.9: "If the DSA powers up in serial mode (P̅/S = high) all the parallel '
                                  'control inputs DI[6:0] must be set to logic low. Before toggling to parallel '
                                  'mode, program the DSA serially to ensure that D[7] is set to logic low." "If '
                                  'the DSA powers up in latched or direct parallel mode, set all parallel pins '
                                  'DI[6:0] to logic LOW before toggling to serial mode (P̅/S = high), and held LOW '
                                  'until the DSA has been programmed serially to ensure bit D[7] is set to logic '
                                  'LOW)." "The sequencing is only required once during power-up."'),
        parallel=('p.8: latched parallel: "hold Latch Enable (LE) low while changing the attenuation state control '
                  'values, then pulse LE high-to-low (per Figure 4) to latch the new attenuation state into the '
                  'device." Direct parallel: "pull the LE line high." Table 4: D6..D0 = 16, 8, 4, 2, 1, 0.5, 0.25 '
                  'dB; all H = 31.75 dB.'),
        serial_word=('p.8: "The serial interface is an 8-bit serial-in, parallel-out shift register buffered by a '
                     'transparent latch." "Serial data is clocked in LSB first." Table 5: word D7..D0, D0 = LSB = '
                     '0.25 dB ... D6 = 16 dB, D7 = L in every row. p.7: attenuation word = 4 x dB value in binary '
                     '(12.5 dB -> 00110010).'),
        serial_latch=('p.8: "load the shift register while holding LE low. To latch the new data into the DSA, '
                      'toggle the LE input high and then low again." Table 6 (p.10): "LE 0, Shift clock ↑: Shift '
                      'register clocked"; "LE ↑, X: Shift register contents transferred to the attenuator core". '
                      'Table 7: FCLK 10 MHz max, TCLKH/TCLKL 30 ns min, TLESU (last CLK rise to LE rise) 10 ns '
                      'min, TLEPW 30 ns min, TSISU/TSIH 10 ns min, TPSSU/TPSIH 100 ns min.'),
    ),
    notes=[
        ('No PUP1/PUP2 pins on this part (unlike older pSemi DSAs). Serial and latched-parallel modes always power '
         'up at 31.75 dB; direct-parallel mode (LE high) presets from C0.25..C16 after 400 us.'),
        'Serial mode = P_N/S high, and all parallel inputs (C0.25..C16) must be low/grounded in serial mode.',
        'VDD 2.3-5.5 V (Table 2), but digital inputs: VIH 1.17 V min, 3.6 V max; abs max 3.6 V (Tables 1-2).',
        "RF1/RF2 must be at 0 VDC (Table 9 note 2); kind 'analog' here (RF port, bidirectional).",
        ('Pin names: Figure 35 prints C0.25, C0.5, C1, C2, C4, C8, C16; Table 9 adds the bit alias in parentheses '
         "(D0..D6). Pin 3 is printed P/S with an overbar over P only -> written 'P_N/S'."),
    ],
)

# TPS7A94: TPS7A9401DSCR, LCSC C5220127
PINS['TPS7A94'] = dict(
    part='TPS7A9401DSCR',
    lcsc='C5220127',
    package='WSON-10 (TI DSC0010J), 3.00 x 3.00 mm, 0.5 mm pitch, exposed thermal pad 1.65 x 2.4 mm',
    source=('datasheets/tps7a94.pdf, TI SBVS336C (September 2021, revised June 2023; identical to ti.com symlink '
            "on 2026-11-22); pin figure p.3 Figure 5-1 'DSC Package, 10-Pin WSON (Top View)'; pin table p.3 'Pin "
            "Functions'; abs max p.4 6.1; ranges p.5 6.3 Recommended Operating Conditions; EC p.6-7 6.5; Vout "
            'setting p.28 7.3.1 and p.37 8.1.7; enable p.29 7.3.5, p.32 8.1.2; package p.55 DSC0010J'),
    pins=[
        dict(num='1', name='IN', kind='power_in',
             vmin=1.7,
             vmax=5.7,
             quote=('6.3 Recommended Operating Conditions (p.5): "VIN Input supply voltage range 1.7 5.7 V" (also '
                    '6.5 Electrical Characteristics p.6: "VIN Input supply voltage range 1.7 5.7 V")'),
             function='Input voltage supply pin',
             note=('Abs max IN -0.3 to 6.0 V (6.1, p.4). UVLO: "VUVLO Input supply UVLO VIN rising, no load 1.6 '
                   '(typ) 1.7 (max) V", hysteresis 53 mV typ (6.5, p.6). Regulation needs VIN >= VOUT(nom) + VDO; '
                   'VDO 240 mV max at 1 A, VIN >= 2.0 V (6.5, p.6). CIN 4.7-1000 uF, 10 uF typ (ROC). The LDO '
                   'restarts if VIN < VOUT(NOM) + 90 mV or VIN < VNR/SS + 20 mV in dropout (7.4.2, p.30).')),
        dict(num='2', name='IN', kind='power_in',
             vmin=1.7,
             vmax=5.7,
             quote=('6.3 Recommended Operating Conditions (p.5): "VIN Input supply voltage range 1.7 5.7 V" (also '
                    '6.5 Electrical Characteristics p.6: "VIN Input supply voltage range 1.7 5.7 V")'),
             function='Input voltage supply pin',
             note=('Abs max IN -0.3 to 6.0 V (6.1, p.4). UVLO: "VUVLO Input supply UVLO VIN rising, no load 1.6 '
                   '(typ) 1.7 (max) V", hysteresis 53 mV typ (6.5, p.6). Regulation needs VIN >= VOUT(nom) + VDO; '
                   'VDO 240 mV max at 1 A, VIN >= 2.0 V (6.5, p.6). CIN 4.7-1000 uF, 10 uF typ (ROC). The LDO '
                   'restarts if VIN < VOUT(NOM) + 90 mV or VIN < VNR/SS + 20 mV in dropout (7.4.2, p.30).')),
        dict(num='3', name='EN_UV', kind='input',
             function=('Precision enable and undervoltage lockout pin. On when VEN_UV >= VIH(EN_UV) (1.20 / 1.22 / '
                       '1.25 V min/typ/max, rising), 150 mV typ hysteresis.'),
             note=('8.1.2 (p.32): "The EN_UV pin does not incorporate an internal pulldown resistor to GND and '
                   'must not be left floating." Abs max EN_UV -0.3 to 6.0 V (6.1), a fixed limit, not referred to '
                   'VIN; IEN_UV +/-1 uA specified for "VIN = 5.7 V, 0 V <= VEN_UV <= 5.5 V" (6.5 p.7). The sheet '
                   'does not forbid EN_UV above IN. "a zener diode can be needed between the EN_UV pin and ground '
                   'to comply with the absolute maximum ratings on this pin" (p.33).')),
        dict(num='4', name='PG', kind='output',
             function='Open-drain, power-good indicator pin for the LDO output voltage.',
             note=('Abs max -0.3 to 6.0 V, 5 mA sink. RPG pull-up 10-100 kOhm (ROC). "If PG functionality is not '
                   'used, leave this pin floating or connected to GND." (8.1.5, p.34).')),
        dict(num='5', name='FB_PG', kind='analog',
             function=('Power-good feedback pin: divider from OUT sets the PG threshold (VFB_PG 0.2 V trip) and '
                       'its parallel impedance (<12.5k / <50k / <100k) scales the current limit to 100/80/60 %.'),
             note=('Abs max -0.3 to 1.5 V. 8.1.5 (p.34): "The FB_PG pin must not be left floating because this pin '
                   'represents an analog input to the device internal logic and the input impedance is sampled '
                   'during device start up."')),
        dict(num='6', name='GND', kind='ground', function='Ground pin'),
        dict(num='7', name='NR/SS', kind='analog',
             function=('Output voltage set and noise-reduction pin: RNR/SS to GND sets VOUT = INR/SS x RNR/SS '
                       '(INR/SS = 150 uA typ); CNR/SS in parallel filters noise and sets soft-start.'),
             note=('ROC: "CNR/SS Noise-reduction capacitor 1 4.7 100 uF". Abs max -0.3 to 6.0 V. Actively '
                   'discharged (RPULLDOWN_NRSS 15 Ohm typ) when disabled, IN in UVLO, or VOUT > VIN (7.3.6).')),
        dict(num='8', name='SNS', kind='analog',
             function=('Output sense pin (input to the error amplifier); Kelvin-connect to the output capacitor '
                       'and load.'),
             note=('8.4.1.1 (p.51): "Kelvin connects the SNS pin through a low-impedance connection to the output '
                   'capacitor and load for optimal transient performance. Do not float this pin."')),
        dict(num='9', name='OUT', kind='power_out',
             function="Regulated output pin (the LDO's regulated rail, 0.4 V to VIN - VDO, up to 1 A).",
             note=('Abs max OUT -0.3 to VIN + 0.3 V (6.1). COUT 4.7-1000 uF, 10 uF typ, ESR 1-20 mOhm (ROC). '
                   'Actively discharged (RPULLDOWN 195 Ohm typ) when disabled.')),
        dict(num='10', name='OUT', kind='passive',
             function="Regulated output pin (the LDO's regulated rail, 0.4 V to VIN - VDO, up to 1 A)."),
        dict(num='EP', name='Thermal pad', kind='ground',
             function=('The thermal pad is electrically connected to the GND pin; connect to a large-area GND '
                       'plane (8.4.1.1).')),
    ],
    vout_setting=dict(
        method=('7.3.1 (p.28): "the input signal (VNR/SS) is generated by the internal current source (INR/SS) and '
                'the external resistor (RNR/SS). Because the error amplifier is always operating in unity-gain '
                'configuration, the LDO output voltage is directly programmed by the VNR/SS voltage." Figure 7-1: '
                '"VOUT = INR/SS × RNR/SS."'),
        formula='VOUT = INR/SS x RNR/SS  (resistor from NR/SS to GND)',
        reference=('INR/SS = 150 uA typical (7.3.1 Figure 7-1 "INR/SS = 150µA"; 6.5 p.6 "INR/SS NR/SS pin current '
                   'VIN = 1.7 V, IOUT = 1 mA, VOUT = 1.2 V 150 µA"); accuracy -1 %..+1 % for 1.2 V <= VOUT <= 5.1 '
                   'V, -1.5 %..+1.5 % for 0.4 V <= VOUT < 1.2 V (6.5 p.6). Output offset VOS (VNR/SS - VOUT) +/-2 '
                   'mV max for 1.2-5.1 V.'),
        example='3.3 V -> RNR/SS = 22.0 kOhm (3.3 V / 150 uA); arithmetic, not a data-sheet table value.',
        feedback=('There is no FB divider for the output voltage: the error amplifier is unity gain and senses '
                  'VOUT at SNS (pin 8), which is Kelvin-connected to OUT at the load. FB_PG (pin 5) is only the '
                  'power-good / current-limit divider.'),
        noise_softstart=('8.1.7 (p.37): "Connecting a capacitor from this pin to GND significantly reduces the '
                         'output noise, limits the input inrush-current, and soft-starts the output voltage." "For '
                         'low-noise applications, use a 4.7-μF CNR/SS". Equation 3: "Soft-Start Time (tSS) = '
                         '(VOUT(target) × CNR/SS) / (INR/SS + IFAST_SS)", IFAST_SS 2.1 mA typ (VIN >= 2.5 V). '
                         'Equation 4: "fcutoff = 1 / (2 × π × RNR/SS × CNR/SS)".'),
        vout_range='6.3 ROC: "VOUT Output voltage range 0.4 VIN - VDO V"; "IOUT Output current 0 1 A".',
    ),
    notes=[
        'Output voltage is set by one resistor NR/SS->GND: VOUT = 150 uA x RNR/SS (see vout_setting).',
        ("Enable: 7.3.5 (p.29) 'The precision enable circuit allows a simple sequencing of multiple power supplies "
         "with a resistor divider from another supply.' Equations 1-2 (p.33) size the IN->EN_UV->GND divider. "
         'EN_UV must not float (no internal pull-down).'),
        'Pins that must not float: EN_UV, FB_PG, SNS. PG may float or be grounded if unused.',
        ("8.1.1 (p.32) overshoot prevention: avoid restarts by 'Using an input supply with a ramp rate faster than "
         "the set output voltage time constant formed by CNR/SS || RNR/SS'. No other IN/EN ordering rule is given."),
        ("OUT abs max is VIN + 0.3 V: do not back-drive OUT above IN (7.3.6 lists 'output voltage greater than the "
         "input voltage' as a condition that turns on the discharge FETs)."),
        ("Part suffix: 9.1.2 Table 9-2 'TPS7A9401 yyy z: yyy is the package designator. z is the package "
         "quantity.' (DSC = WSON-10, R = 3000/reel). The sheet has no device-comparison table and does not explain "
         "'01'; TPS7A9401 is the only orderable base number listed."),
        ("Data-sheet inconsistency (does not change wiring): the pin table calls SNS 'the input to the "
         "noninverting terminal of the error amplifier', while 8.1.7 calls NR/SS 'the input to the inverting "
         "terminal of the error amplifier'."),
    ],
)

# STM32G071CB: STM32G071CBU6, LCSC C529343
PINS['STM32G071CB'] = dict(
    part='STM32G071CBU6',
    lcsc='C529343',
    package='UFQFPN48 7 x 7 mm, 0.5 mm pitch, exposed pad 5.6 x 5.6 mm typ (ST outline A0B9)',
    source=("datasheets/stm32g071cb.pdf, ST DS12232 Rev 5 (June 2025); pin figure p.40 Figure 8 'STM32G071CxU "
            "UFQFPN48 pinout'; pin table pp.42-48 Table 12 'Pin assignment and description' (LQFP48 / UFQFPN48 "
            'column) with Table 11 legend p.42; alternate functions pp.49-52 Tables 13-17; ranges p.56 Table 21 '
            "'General operating conditions', p.17 sec 3.7.1 'Power supply schemes', p.87 Table 58, p.94 Table 61, "
            'p.57 Table 22; injection pp.55-56 Tables 18-19, p.80 Table 50; EP p.128 Figure 45 note 3, p.129 Table '
            '83'),
    pins=[
        dict(num='1', name='PC13', kind='bidir',
             function=('GPIO PC13; I/O structure FT (5 V tolerant I/O); RTC-domain pin: supplied through the power '
                       'switch, output limited (Table 12 notes 1, 2)'),
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 12 note 1: 'PC13, PC14 and "
                   'PC15 are supplied through the power switch. Since the switch only sinks a limited amount of '
                   'current (3 mA), the use of GPIOs PC13 to PC15 in output mode is limited: - The speed should '
                   'not exceed 2 MHz with a maximum load of 30 pF - These GPIOs must not be used as current '
                   "sources (for example to drive a LED).' Note 2 (paraphrased): after an RTC-domain power-up "
                   'their function depends on the RTC registers, which are not reset by a system reset.'),
             alt=['AF2:TIM1_BKIN', 'WKUP2'],
             alt_other=['TAMP_IN1', 'RTC_TS', 'RTC_OUT1']),
        dict(num='2', name='PC14-OSC32_IN', kind='bidir',
             function=('GPIO PC14; I/O structure FT (5 V tolerant I/O); LSE 32.768 kHz crystal input (OSC32_IN); '
                       'RTC-domain pin (Table 12 notes 1, 2)'),
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 12 note 1: 'PC13, PC14 and "
                   'PC15 are supplied through the power switch. Since the switch only sinks a limited amount of '
                   'current (3 mA), the use of GPIOs PC13 to PC15 in output mode is limited: - The speed should '
                   'not exceed 2 MHz with a maximum load of 30 pF - These GPIOs must not be used as current '
                   "sources (for example to drive a LED).' Note 2 (paraphrased): after an RTC-domain power-up "
                   'their function depends on the RTC registers, which are not reset by a system reset.'),
             alt=['AF2:TIM1_BKIN2', 'OSC32_IN'],
             alt_other=[]),
        dict(num='3', name='PC15-OSC32_OUT', kind='bidir',
             function=('GPIO PC15; I/O structure FT (5 V tolerant I/O); LSE crystal output (OSC32_OUT); RTC-domain '
                       'pin (Table 12 notes 1, 2)'),
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 12 note 1: 'PC13, PC14 and "
                   'PC15 are supplied through the power switch. Since the switch only sinks a limited amount of '
                   'current (3 mA), the use of GPIOs PC13 to PC15 in output mode is limited: - The speed should '
                   'not exceed 2 MHz with a maximum load of 30 pF - These GPIOs must not be used as current '
                   "sources (for example to drive a LED).' Note 2 (paraphrased): after an RTC-domain power-up "
                   'their function depends on the RTC registers, which are not reset by a system reset.'),
             alt=['AF2:TIM15_BKIN', 'OSC32_OUT'],
             alt_other=['AF0:OSC32_EN', 'AF1:OSC_EN']),
        dict(num='4', name='VBAT', kind='power_in',
             vmin=1.55,
             vmax=3.6,
             quote='Table 21 General operating conditions (p.56): "VBAT Backup operating voltage - 1.55 3.6 V"',
             function='Backup supply for RTC, TAMP, LSE oscillator and backup registers',
             note=('Supplies RTC, TAMP, LSE and backup registers through a power switch when VDD is absent (sec '
                   '3.7.1). Must be connected, not left floating (Table 19 note 1, quoted on VDD/VDDA). Sec 3.7.6: '
                   "'If both voltages are valid, the RTC domain is supplied from VDD.' and 'An internal circuit "
                   'for charging the battery on VBAT pin can be activated if the VDD voltage is within a valid '
                   "range.' No VBAT-vs-VDD sequencing rule found in the data sheet; with no battery, tying VBAT to "
                   'VDD satisfies both rules.')),
        dict(num='5', name='VREF+', kind='power_in',
             vmin=2.0,
             vmax=3.6,
             quote=('Section 3.7.1 (p.17): "When VDDA < 2 V, VREF+ must be equal to VDDA. When VDDA >= 2 V, VREF+ '
                    'must be between 2 V and VDDA. It can be grounded when the analog peripherals using VREF+ are '
                    'not active." Table 58 ADC characteristics (p.87): "VREF+ Positive reference voltage VDDA >= 2 '
                    'V 2 - VDDA V; VDDA < 2 V VDDA"'),
             function='Positive reference for ADC/DAC (input), or VREFBUF output (additional function VREF_OUT)',
             note=('vmax is really VDDA (this package: the VDD/VDDA pin), not a fixed 3.6 V. Abs max (Table 18): '
                   "'External voltage on VREF+ pin -0.3 Min(VDD + 0.4, 4.0) V', so VREF+ must not rise ahead of "
                   'VDD by more than 0.4 V during power-up. Table 61 DAC (p.94): VREF+ min 1.80 V (1.71 V if '
                   'DAC_OUT pin unused). If VREFBUF is enabled this pin is an OUTPUT (2.048 V or 2.5 V, Table 63) '
                   "and needs 100 nF + 1 uF (Figure 13 note 2); then it must not be driven externally ('An "
                   'external voltage reference can be provided through the VREF+ pin when the internal voltage '
                   "reference buffer is disabled', sec 3.16).")),
        dict(num='6', name='VDD/VDDA', kind='power_in',
             vmin=1.7,
             vmax=3.6,
             quote=('Table 21 General operating conditions (p.56): "VDD Standard operating voltage - 1.7(1) 3.6 V" '
                    '[note 1: "When RESET is released functionality is guaranteed down to VPDR min."]; same table: '
                    '"VDDA Analog supply voltage For ADC and COMP operation 1.62 3.6 / For DAC operation 1.8 3.6 / '
                    'For VREFBUF operation 2.4 3.6 V"'),
             function=('Supply: VDD (regulator, system analog), VDDA (ADC, DAC, COMP, VREFBUF) and VDDIO1 (I/O) '
                       'bonded to one pin'),
             note=("VDD and VDDA are one pin in this package (sec 3.7.1: 'VDDA voltage level is identical to VDD "
                   "voltage as it is provided externally through VDD/VDDA pin'; VDDIO1 = VDD likewise). So the DAC "
                   'needs this rail >= 1.8 V and VREFBUF needs >= 2.4 V (>= 2.8 V for its 2.5 V setting, sec '
                   '3.7.1). Decouple 100 nF + 4.7 uF (Figure 13). Table 22 (p.57): VDD falling slew rate min 10 '
                   "us/V (ULPEN=0); rising: no limit. Table 19 note 1: 'All main power (VDD/VDDA, VBAT) and ground "
                   '(VSS/VSSA) pins must always be connected to the external power supplies, in the permitted '
                   "range.'")),
        dict(num='7', name='VSS/VSSA', kind='ground', function='Ground: VSS and VSSA bonded to one pin'),
        dict(num='8', name='PF0-OSC_IN', kind='bidir',
             function=('GPIO PF0; I/O structure FT (5 V tolerant I/O); HSE 4-48 MHz crystal / external clock input '
                       '(OSC_IN)'),
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF2:TIM14_CH1', 'OSC_IN'],
             alt_other=[]),
        dict(num='9', name='PF1-OSC_OUT', kind='bidir',
             function='GPIO PF1; I/O structure FT (5 V tolerant I/O); HSE crystal output (OSC_OUT)',
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF2:TIM15_CH1N', 'OSC_OUT'],
             alt_other=['AF0:OSC_EN']),
        dict(num='10', name='PF2-NRST', kind='bidir',
             function=('GPIO PF2; I/O structure RST, FT (RST: reset pin with weak pull-up when configured as '
                       'reset, FT as GPIO); NRST: reset input/output with permanent weak pull-up RPU 25-55 kOhm '
                       '(Table 55), or GPIO PF2'),
             note=('As RST (reset mode) Table 21 VIN max VDD + 0.3 V: do not drive high while VDD is off; as GPIO '
                   "it is FT. Figure 23 note 2: 'The user must ensure that, upon power-on, the level on the NRST "
                   'pin can exceed the minimum VIH(NRST) level. Otherwise, the device does not exit the power-on '
                   "reset. This applies to any PF2-NRST configuration set, the GPIO mode inclusive.' Recommended "
                   '0.1 uF to ground close to the pin (Figure 23).'),
             alt=['NRST'],
             alt_other=['AF0:MCO']),
        dict(num='11', name='PA0', kind='bidir',
             function='GPIO PA0; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF0:SPI2_SCK', 'AF1:USART2_CTS', 'AF2:TIM2_CH1_ETR', 'AF4:USART4_TX', 'ADC_IN0', 'WKUP1'],
             alt_other=['AF5:LPTIM1_OUT', 'AF6:UCPD2_FRSTX', 'AF7:COMP1_OUT', 'COMP1_INM', 'TAMP_IN2']),
        dict(num='12', name='PA1', kind='bidir',
             function='GPIO PA1; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=[
                 'AF0:SPI1_SCK/I2S1_CK',
                 'AF1:USART2_RTS_DE_CK',
                 'AF2:TIM2_CH2',
                 'AF4:USART4_RX',
                 'AF5:TIM15_CH1N',
                 'AF6:I2C1_SMBA',
                 'ADC_IN1',
             ],
             alt_other=['AF7:EVENTOUT', 'COMP1_INP']),
        dict(num='13', name='PA2', kind='bidir',
             function='GPIO PA2; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=[
                 'AF0:SPI1_MOSI/I2S1_SD',
                 'AF1:USART2_TX',
                 'AF2:TIM2_CH3',
                 'AF5:TIM15_CH1',
                 'AF6:LPUART1_TX',
                 'ADC_IN2',
                 'WKUP4',
             ],
             alt_other=['AF4:UCPD1_FRSTX', 'AF7:COMP2_OUT', 'COMP2_INM', 'LSCO']),
        dict(num='14', name='PA3', kind='bidir',
             function='GPIO PA3; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF0:SPI2_MISO', 'AF1:USART2_RX', 'AF2:TIM2_CH4', 'AF5:TIM15_CH2', 'AF6:LPUART1_RX', 'ADC_IN3'],
             alt_other=['AF4:UCPD2_FRSTX', 'AF7:EVENTOUT', 'COMP2_INP']),
        dict(num='15', name='PA4', kind='bidir',
             function=('GPIO PA4; I/O structure TT_a (3.6 V tolerant I/O (NOT 5 V tolerant; VIN max VDDA+0.3 V) '
                       'with analog switch)'),
             note=('TT_a: not 5 V tolerant. Table 21: VIN max VDDA + 0.3 V, so do not drive above 0.3 V while '
                   'VDD/VDDA is off. Table 19: injected current -5 / 0 mA (no positive injection allowed); Table '
                   '50: PA4, PA5 functional susceptibility -5 / 0 mA.'),
             alt=['AF0:SPI1_NSS/I2S1_WS', 'AF1:SPI2_MOSI', 'AF4:TIM14_CH1', 'ADC_IN4', 'DAC_OUT1'],
             alt_other=['AF5:LPTIM2_OUT', 'AF6:UCPD2_FRSTX', 'AF7:EVENTOUT', 'RTC_OUT2']),
        dict(num='16', name='PA5', kind='bidir',
             function=('GPIO PA5; I/O structure TT_a (3.6 V tolerant I/O (NOT 5 V tolerant; VIN max VDDA+0.3 V) '
                       'with analog switch)'),
             note=('TT_a: not 5 V tolerant. Table 21: VIN max VDDA + 0.3 V, so do not drive above 0.3 V while '
                   'VDD/VDDA is off. Table 19: injected current -5 / 0 mA (no positive injection allowed); Table '
                   '50: PA4, PA5 functional susceptibility -5 / 0 mA.'),
             alt=['AF0:SPI1_SCK/I2S1_CK', 'AF2:TIM2_CH1_ETR', 'AF4:USART3_TX', 'ADC_IN5', 'DAC_OUT2'],
             alt_other=['AF1:CEC', 'AF5:LPTIM2_ETR', 'AF6:UCPD1_FRSTX', 'AF7:EVENTOUT']),
        dict(num='17', name='PA6', kind='bidir',
             function='GPIO PA6; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2). Table 50: negative injection '
                   "susceptibility 0 mA on PA6, PB0, PB3 (others -5 mA). Table 18 note 3: 'When an FT_a pin is "
                   "used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=[
                 'AF0:SPI1_MISO/I2S1_MCK',
                 'AF1:TIM3_CH1',
                 'AF2:TIM1_BKIN',
                 'AF4:USART3_CTS',
                 'AF5:TIM16_CH1',
                 'AF6:LPUART1_CTS',
                 'ADC_IN6',
             ],
             alt_other=['AF7:COMP1_OUT']),
        dict(num='18', name='PA7', kind='bidir',
             function='GPIO PA7; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=[
                 'AF0:SPI1_MOSI/I2S1_SD',
                 'AF1:TIM3_CH2',
                 'AF2:TIM1_CH1N',
                 'AF4:TIM14_CH1',
                 'AF5:TIM17_CH1',
                 'ADC_IN7',
             ],
             alt_other=['AF6:UCPD1_FRSTX', 'AF7:COMP2_OUT']),
        dict(num='19', name='PB0', kind='bidir',
             function='GPIO PB0; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2). Table 50: negative injection '
                   "susceptibility 0 mA on PA6, PB0, PB3 (others -5 mA). Table 18 note 3: 'When an FT_a pin is "
                   "used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF0:SPI1_NSS/I2S1_WS', 'AF1:TIM3_CH3', 'AF2:TIM1_CH2N', 'AF4:USART3_RX', 'ADC_IN8'],
             alt_other=['AF5:LPTIM1_OUT', 'AF6:UCPD1_FRSTX', 'AF7:COMP1_OUT']),
        dict(num='20', name='PB1', kind='bidir',
             function='GPIO PB1; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=[
                 'AF0:TIM14_CH1',
                 'AF1:TIM3_CH4',
                 'AF2:TIM1_CH3N',
                 'AF4:USART3_RTS_DE_CK',
                 'AF6:LPUART1_RTS_DE',
                 'ADC_IN9',
             ],
             alt_other=['AF5:LPTIM2_IN1', 'AF7:EVENTOUT', 'COMP1_INM']),
        dict(num='21', name='PB2', kind='bidir',
             function='GPIO PB2; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF1:SPI2_MISO', 'AF4:USART3_TX', 'ADC_IN10'],
             alt_other=['AF5:LPTIM1_OUT', 'AF7:EVENTOUT', 'COMP1_INP']),
        dict(num='22', name='PB10', kind='bidir',
             function='GPIO PB10; I/O structure FT_fa (5 V tolerant I/O, Fm+ capable, analog switch)',
             note=('FT_fa: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF1:LPUART1_RX', 'AF2:TIM2_CH3', 'AF4:USART3_TX', 'AF5:SPI2_SCK', 'AF6:I2C2_SCL', 'ADC_IN11'],
             alt_other=['AF0:CEC', 'AF7:COMP1_OUT']),
        dict(num='23', name='PB11', kind='bidir',
             function='GPIO PB11; I/O structure FT_fa (5 V tolerant I/O, Fm+ capable, analog switch)',
             note=('FT_fa: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SPI2_MOSI', 'AF1:LPUART1_TX', 'AF2:TIM2_CH4', 'AF4:USART3_RX', 'AF6:I2C2_SDA', 'ADC_IN15'],
             alt_other=['AF7:COMP2_OUT']),
        dict(num='24', name='PB12', kind='bidir',
             function='GPIO PB12; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF0:SPI2_NSS', 'AF1:LPUART1_RTS_DE', 'AF2:TIM1_BKIN', 'AF5:TIM15_BKIN', 'ADC_IN16'],
             alt_other=['AF6:UCPD2_FRSTX', 'AF7:EVENTOUT']),
        dict(num='25', name='PB13', kind='bidir',
             function='GPIO PB13; I/O structure FT_f (5 V tolerant I/O, Fm+ capable)',
             note=('FT_f: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=[
                 'AF0:SPI2_SCK',
                 'AF1:LPUART1_CTS',
                 'AF2:TIM1_CH1N',
                 'AF4:USART3_CTS',
                 'AF5:TIM15_CH1N',
                 'AF6:I2C2_SCL',
             ],
             alt_other=['AF7:EVENTOUT']),
        dict(num='26', name='PB14', kind='bidir',
             function='GPIO PB14; I/O structure FT_f (5 V tolerant I/O, Fm+ capable)',
             note=('FT_f: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SPI2_MISO', 'AF2:TIM1_CH2N', 'AF4:USART3_RTS_DE_CK', 'AF5:TIM15_CH1', 'AF6:I2C2_SDA'],
             alt_other=['AF1:UCPD1_FRSTX', 'AF7:EVENTOUT']),
        dict(num='27', name='PB15', kind='bidir',
             function='GPIO PB15; I/O structure FT_c (5 V tolerant I/O, USB-C PD capable (VIN max 5.0 V))',
             note=("FT_c: Table 21 VIN -0.3 to 5.0 V (independent of VDD). Table 12 note 4: 'Upon reset, a "
                   'pull-down resistor might be present on PA8, PB15, PD0, or PD2, depending on the voltage level '
                   'on PA9/PC6, PA10/PB0, PD1, and PD3, respectively. In order to disable this resistor, strobe '
                   "the UCPDx_STROBE bit of the SYSCFG_CFGR1 register during start-up sequence.'"),
             alt=['AF0:SPI2_MOSI', 'AF2:TIM1_CH3N', 'AF4:TIM15_CH1N', 'AF5:TIM15_CH2'],
             alt_other=['AF7:EVENTOUT', 'UCPD1_CC2', 'RTC_REFIN']),
        dict(num='28', name='PA8', kind='bidir',
             function='GPIO PA8; I/O structure FT_c (5 V tolerant I/O, USB-C PD capable (VIN max 5.0 V))',
             note=("FT_c: Table 21 VIN -0.3 to 5.0 V (independent of VDD). Table 12 note 4: 'Upon reset, a "
                   'pull-down resistor might be present on PA8, PB15, PD0, or PD2, depending on the voltage level '
                   'on PA9/PC6, PA10/PB0, PD1, and PD3, respectively. In order to disable this resistor, strobe '
                   "the UCPDx_STROBE bit of the SYSCFG_CFGR1 register during start-up sequence.'"),
             alt=['AF1:SPI2_NSS', 'AF2:TIM1_CH1'],
             alt_other=['AF0:MCO', 'AF5:LPTIM2_OUT', 'AF7:EVENTOUT', 'UCPD1_CC1']),
        dict(num='29', name='PA9', kind='bidir',
             function=('GPIO PA9; I/O structure FT_fd (5 V tolerant I/O, Fm+ capable, USB-C PD dead-battery '
                       'function)'),
             note=('FT_fd: dead-battery pin; its level at reset controls the pull-down on PA8 (Table 12 note 4, '
                   'quoted on PA8). Table 21 VIN max Min(VDD + 3.6, 5.5) V.'),
             alt=['AF1:USART1_TX', 'AF2:TIM1_CH2', 'AF4:SPI2_MISO', 'AF5:TIM15_BKIN', 'AF6:I2C1_SCL'],
             alt_other=['AF0:MCO', 'AF7:EVENTOUT', 'UCPD1_DBCC1']),
        dict(num='30', name='PC6', kind='bidir',
             function='GPIO PC6; I/O structure FT (5 V tolerant I/O)',
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF1:TIM3_CH1', 'AF2:TIM2_CH3'],
             alt_other=['AF0:UCPD1_FRSTX']),
        dict(num='31', name='PC7', kind='bidir',
             function='GPIO PC7; I/O structure FT (5 V tolerant I/O)',
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF1:TIM3_CH2', 'AF2:TIM2_CH4'],
             alt_other=['AF0:UCPD2_FRSTX']),
        dict(num='32', name='PA10', kind='bidir',
             function=('GPIO PA10; I/O structure FT_fd (5 V tolerant I/O, Fm+ capable, USB-C PD dead-battery '
                       'function)'),
             note=('FT_fd: dead-battery pin; its level at reset controls the pull-down on PB15 (Table 12 note 4, '
                   'quoted on PA8). Table 21 VIN max Min(VDD + 3.6, 5.5) V.'),
             alt=['AF0:SPI2_MOSI', 'AF1:USART1_RX', 'AF2:TIM1_CH3', 'AF5:TIM17_BKIN', 'AF6:I2C1_SDA'],
             alt_other=['AF7:EVENTOUT', 'UCPD1_DBCC2']),
        dict(num='33', name='PA11 [PA9]', kind='bidir',
             function=('GPIO PA11; I/O structure FT_f (5 V tolerant I/O, Fm+ capable); PA11 by default, PA9 can be '
                       'remapped onto this pin via SYSCFG_CFGR1 (Table 12 note 5)'),
             note=('FT_f: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SPI1_MISO/I2S1_MCK', 'AF1:USART1_CTS', 'AF2:TIM1_CH4', 'AF5:TIM1_BKIN2', 'AF6:I2C2_SCL'],
             alt_other=['AF7:COMP1_OUT']),
        dict(num='34', name='PA12 [PA10]', kind='bidir',
             function=('GPIO PA12; I/O structure FT_f (5 V tolerant I/O, Fm+ capable); PA12 by default, PA10 can '
                       'be remapped onto this pin via SYSCFG_CFGR1 (Table 12 note 5)'),
             note=('FT_f: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SPI1_MOSI/I2S1_SD', 'AF1:USART1_RTS_DE_CK', 'AF2:TIM1_ETR', 'AF6:I2C2_SDA'],
             alt_other=['AF5:I2S_CKIN', 'AF7:COMP2_OUT']),
        dict(num='35', name='PA13', kind='bidir',
             function=('GPIO PA13; I/O structure FT (5 V tolerant I/O); SWDIO after reset, internal pull-up on '
                       '(Table 12 note 6)'),
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SWDIO'],
             alt_other=['AF1:IR_OUT', 'AF7:EVENTOUT']),
        dict(num='36', name='PA14-BOOT0', kind='bidir',
             function=('GPIO PA14; I/O structure FT (5 V tolerant I/O); SWCLK after reset, internal pull-down on '
                       '(Table 12 note 6); BOOT0 boot pin (additional function)'),
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SWCLK', 'AF1:USART2_TX', 'BOOT0'],
             alt_other=['AF7:EVENTOUT']),
        dict(num='37', name='PA15', kind='bidir',
             function='GPIO PA15; I/O structure FT (5 V tolerant I/O)',
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=[
                 'AF0:SPI1_NSS/I2S1_WS',
                 'AF1:USART2_RX',
                 'AF2:TIM2_CH1_ETR',
                 'AF4:USART4_RTS_DE_CK',
                 'AF5:USART3_RTS_DE_CK',
             ],
             alt_other=['AF7:EVENTOUT']),
        dict(num='38', name='PD0', kind='bidir',
             function='GPIO PD0; I/O structure FT_c (5 V tolerant I/O, USB-C PD capable (VIN max 5.0 V))',
             note=("FT_c: Table 21 VIN -0.3 to 5.0 V (independent of VDD). Table 12 note 4: 'Upon reset, a "
                   'pull-down resistor might be present on PA8, PB15, PD0, or PD2, depending on the voltage level '
                   'on PA9/PC6, PA10/PB0, PD1, and PD3, respectively. In order to disable this resistor, strobe '
                   "the UCPDx_STROBE bit of the SYSCFG_CFGR1 register during start-up sequence.'"),
             alt=['AF1:SPI2_NSS', 'AF2:TIM16_CH1'],
             alt_other=['AF0:EVENTOUT', 'UCPD2_CC1']),
        dict(num='39', name='PD1', kind='bidir',
             function='GPIO PD1; I/O structure FT_d (5 V tolerant I/O, USB-C PD dead-battery function)',
             note=('FT_d: dead-battery pin; its level at reset controls the pull-down on PD0 (Table 12 note 4, '
                   'quoted on PA8). Table 21 VIN max Min(VDD + 3.6, 5.5) V.'),
             alt=['AF1:SPI2_SCK', 'AF2:TIM17_CH1'],
             alt_other=['AF0:EVENTOUT', 'UCPD2_DBCC1']),
        dict(num='40', name='PD2', kind='bidir',
             function='GPIO PD2; I/O structure FT_c (5 V tolerant I/O, USB-C PD capable (VIN max 5.0 V))',
             note=("FT_c: Table 21 VIN -0.3 to 5.0 V (independent of VDD). Table 12 note 4: 'Upon reset, a "
                   'pull-down resistor might be present on PA8, PB15, PD0, or PD2, depending on the voltage level '
                   'on PA9/PC6, PA10/PB0, PD1, and PD3, respectively. In order to disable this resistor, strobe '
                   "the UCPDx_STROBE bit of the SYSCFG_CFGR1 register during start-up sequence.'"),
             alt=['AF0:USART3_RTS_DE_CK', 'AF1:TIM3_ETR', 'AF2:TIM1_CH1N'],
             alt_other=['UCPD2_CC2']),
        dict(num='41', name='PD3', kind='bidir',
             function='GPIO PD3; I/O structure FT_d (5 V tolerant I/O, USB-C PD dead-battery function)',
             note=('FT_d: dead-battery pin; its level at reset controls the pull-down on PD2 (Table 12 note 4, '
                   'quoted on PA8). Table 21 VIN max Min(VDD + 3.6, 5.5) V.'),
             alt=['AF0:USART2_CTS', 'AF1:SPI2_MISO', 'AF2:TIM1_CH2N'],
             alt_other=['UCPD2_DBCC2']),
        dict(num='42', name='PB3', kind='bidir',
             function='GPIO PB3; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2). Table 50: negative injection '
                   "susceptibility 0 mA on PA6, PB0, PB3 (others -5 mA). Table 18 note 3: 'When an FT_a pin is "
                   "used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF0:SPI1_SCK/I2S1_CK', 'AF1:TIM1_CH2', 'AF2:TIM2_CH2', 'AF4:USART1_RTS_DE_CK'],
             alt_other=['AF7:EVENTOUT', 'COMP2_INM']),
        dict(num='43', name='PB4', kind='bidir',
             function='GPIO PB4; I/O structure FT_a (5 V tolerant I/O with analog switch)',
             note=('FT_a: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   "internal pull-up/down must be disabled (Table 21 note 2). Table 18 note 3: 'When an FT_a pin "
                   "is used by an analog peripheral such as ADC, the maximum VIN is 4 V.'"),
             alt=['AF0:SPI1_MISO/I2S1_MCK', 'AF1:TIM3_CH1', 'AF4:USART1_CTS', 'AF5:TIM17_BKIN'],
             alt_other=['AF7:EVENTOUT', 'COMP2_INP']),
        dict(num='44', name='PB5', kind='bidir',
             function='GPIO PB5; I/O structure FT (5 V tolerant I/O)',
             note=('FT: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:SPI1_MOSI/I2S1_SD', 'AF1:TIM3_CH2', 'AF2:TIM16_BKIN', 'AF6:I2C1_SMBA', 'WKUP6'],
             alt_other=['AF5:LPTIM1_IN1', 'AF7:COMP2_OUT']),
        dict(num='45', name='PB6', kind='bidir',
             function='GPIO PB6; I/O structure FT_fa (5 V tolerant I/O, Fm+ capable, analog switch)',
             note=('FT_fa: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:USART1_TX', 'AF1:TIM1_CH3', 'AF2:TIM16_CH1N', 'AF4:SPI2_MISO', 'AF6:I2C1_SCL'],
             alt_other=['AF5:LPTIM1_ETR', 'AF7:EVENTOUT', 'COMP2_INP']),
        dict(num='46', name='PB7', kind='bidir',
             function='GPIO PB7; I/O structure FT_fa (5 V tolerant I/O, Fm+ capable, analog switch)',
             note=('FT_fa: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF0:USART1_RX', 'AF1:SPI2_MOSI', 'AF2:TIM17_CH1N', 'AF4:USART4_CTS', 'AF6:I2C1_SDA'],
             alt_other=['AF5:LPTIM1_IN2', 'AF7:EVENTOUT', 'COMP2_INM', 'PVD_IN']),
        dict(num='47', name='PB8', kind='bidir',
             function='GPIO PB8; I/O structure FT_f (5 V tolerant I/O, Fm+ capable)',
             note=('FT_f: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF1:SPI2_SCK', 'AF2:TIM16_CH1', 'AF4:USART3_TX', 'AF5:TIM15_BKIN', 'AF6:I2C1_SCL'],
             alt_other=['AF0:CEC', 'AF7:EVENTOUT']),
        dict(num='48', name='PB9', kind='bidir',
             function='GPIO PB9; I/O structure FT_f (5 V tolerant I/O, Fm+ capable)',
             note=('FT_f: Table 21 VIN max Min(VDD + 3.6, 5.5) V (3.6 V with VDD off); abs max VDD + 4.0 V (Table '
                   "18). Positive injection 'not possible' on FT_xx (Table 19 note 3). Above VDD + 0.3 V the "
                   'internal pull-up/down must be disabled (Table 21 note 2).'),
             alt=['AF2:TIM17_CH1', 'AF4:USART3_RX', 'AF5:SPI2_NSS', 'AF6:I2C1_SDA'],
             alt_other=['AF0:IR_OUT', 'AF1:UCPD2_FRSTX', 'AF7:EVENTOUT']),
        dict(num='EP', name='VSS', kind='ground',
             function='Exposed die pad, labelled VSS in Figure 8; 5.6 x 5.6 mm typ (Table 83 D2/E2)',
             note=("Figure 45 note 3: 'There is an exposed die pad on the underside of the UFQFPN48 package. It is "
                   "recommended to connect and solder this back-side pad to PCB ground.' KiCad's symbol and "
                   'footprint number this pad 49.')),
    ],
    notes=[
        ("Pin numbers cross-checked: Figure 8 (rendered, p.40) against Table 12's LQFP48/UFQFPN48 column: all 48 "
         "numbers and names agree. Table 12's 'Alternate functions' column agrees with the AF0-AF7 Tables 13-17 "
         'for every pin.'),
        ("alt lists AF-mapped functions as 'AFn:NAME' (AF number from Tables 13-17) plus additional functions "
         '(ADC_INx, DAC_OUTx, BOOT0, WKUPx, oscillator, NRST) from Table 12; alt_other holds the rest (CEC, '
         'IR_OUT, UCPD, LPTIM, COMP, EVENTOUT, RTC/TAMP, I2S_CKIN, MCO).'),
        'Power: one VDD/VDDA pin (6), one VSS/VSSA pin (7), separate VREF+ (5) and VBAT (4), plus the EP (VSS).',
        ("Boot (sec 3.5, p.16): 'The boot pin is shared with a standard GPIO and can be enabled through the boot "
         'selector option bit. If the BOOT0 pin selects the boot from the main flash memory of which the first '
         "location is empty, the flash memory empty checker forces the boot from the system memory.' The pin is "
         "PA14-BOOT0, whose AF0 is SWCLK; Table 12 note 6: 'Upon reset, these pins are configured as SW debug "
         'alternate functions, and the internal pull-up on PA13 pin and the internal pull-down on PA14 pin are '
         "activated.' The data sheet does not spell out the option-bit names or when BOOT0 is sampled versus SWCLK "
         'use: that is in RM0444 (not read here).'),
        ("Bootloader interfaces (sec 3.5): 'USART on pins PA9/PA10, PC10/PC11, or PA2/PA3; I2C-bus on pins PB6/PB7 "
         "or PB10/PB11; SPI on pins PA4/PA5/PA6/PA7 or PB12/PB13/PB14/PB15'."),
        ("Unpowered / injection (sec 5.3.13): 'current injection to the I/O pins, due to external voltage below "
         'VSS or above VDDIO1 (for standard, 3.3 V-capable I/O pins) should be avoided during normal product '
         "operation.' Table 19: injected current on a FT_xx pin -5 / NA mA (note 3: 'Positive injection is not "
         "possible on these I/Os and does not occur for input voltages lower than the specified maximum value'); "
         'TT_a pin -5 / 0 mA; sum of all |IINJ| 25 mA.'),
        ('Table 21 VIN (I/O input voltage, operating): all except RST, TT_xx, FT_c: -0.3 to Min(VDD + 3.6, 5.5) V; '
         "RST: -0.3 to VDD + 0.3 V; TT_xx: -0.3 to VDDA + 0.3 V; FT_c: -0.3 to 5.0 V. Note 2: 'For operation with "
         "voltage higher than VDD +0.3 V, the internal pull-up and pull-down resistors must be disabled.'"),
        ('UCPD dead-battery pull-downs: Table 12 note 4 (quoted on PA8). On this package PA8, PB15, PD0, PD2 may '
         'come out of reset with a pull-down, depending on PA9, PA10, PD1, PD3.'),
    ],
    kicad_symbol_compare=dict(
        file=('<KiCad share>/symbols/MCU_ST_STM32G0.kicad_symdir/STM32G081CBUx.kicad_sym'),
        identical_numbering=True,
        summary=('Pins 1-48 carry the same port / supply at the same number as DS12232 Figure 8 and Table 12; the '
                 "symbol's pin 49 'VSS' (passive) is the exposed pad. 36 of 48 names are identical; 12 differ only "
                 'in naming style (listed). Every I2C/SPI/USART/LPUART/TIM/ADC/DAC/SWD alternate listed here is '
                 "among the symbol's alternates, except NRST (pin 10) and BOOT0 (pin 36), which the symbol does "
                 'not list. KiCad 10 has no STM32G071C-series (48-pin) symbol of its own; its G071 symbols are '
                 'EBYx, G8UxN, GBUxN, G_8-B_UxN, K8TxN, K8UxN, KBTxN, KBUxN, K_8-B_TxN, K_8-B_UxN and RBIx. The '
                 "symbol's default footprint is Package_DFN_QFN:QFN-48-1EP_7x7mm_P0.5mm_EP5.6x5.6mm (EP 5.6 mm "
                 'matches Table 83 D2/E2 typ).'),
        differences=[
            "pin 2: data sheet 'PC14-OSC32_IN', symbol 'PC14' (OSC32_IN is an alternate)",
            "pin 3: data sheet 'PC15-OSC32_OUT', symbol 'PC15' (OSC32_OUT is an alternate)",
            "pin 6: data sheet 'VDD/VDDA', symbol 'VDD' (power_in)",
            "pin 7: data sheet 'VSS/VSSA', symbol 'VSS' (typed power_in in the symbol)",
            "pin 8: data sheet 'PF0-OSC_IN', symbol 'PF0' (OSC_IN is an alternate)",
            "pin 9: data sheet 'PF1-OSC_OUT', symbol 'PF1' (OSC_OUT is an alternate)",
            "pin 10: data sheet 'PF2-NRST', symbol 'PF2'; NRST is NOT among the symbol's alternates (only RCC_MCO)",
            "pin 29: data sheet 'PA9', symbol 'PA9/UCPD1_DBCC1' (same pin; UCPD1_DBCC1 is its additional function)",
            "pin 32: data sheet 'PA10', symbol 'PA10/UCPD1_DBCC2' (same pin)",
            "pin 33: data sheet 'PA11 [PA9]', symbol 'PA9/PA11' (same pin, remap written differently)",
            "pin 34: data sheet 'PA12 [PA10]', symbol 'PA10/PA12' (same pin)",
            ("pin 36: data sheet 'PA14-BOOT0', symbol 'PA14'; BOOT0 is NOT among the symbol's alternates "
             '(SYS_SWCLK, USART2_TX)'),
            "pin 5 VREF+ is typed 'input' in the symbol (data sheet type S, supply)",
            "EP: symbol pin 49 'VSS' passive; this table calls it 'EP'",
        ],
    ),
)

# TMP117: TMP117AIDRVR, LCSC C699536
PINS['TMP117'] = dict(
    part='TMP117AIDRVR',
    lcsc='C699536',
    package='WSON-6 (DRV) 2 x 2 mm, 0.65 mm pitch (outline DRV0006B), thermal pad (not connected to device ground)',
    source=('datasheets/tmp117.pdf, TI SNOSD82D (June 2018, revised September 2022); pin figure p.4 Figure 5-1 '
            "'DRV Package 6-Pin WSON Top View'; pin table p.4 Table 5-1 Pin Functions; ranges p.5 section 6.3 "
            'Recommended Operating Conditions; address table p.21 Table 7-2'),
    pins=[
        dict(num='1', name='SCL', kind='input', function='Serial clock (I2C/SMBus); never driven by the TMP117'),
        dict(num='2', name='GND', kind='ground', function='Ground'),
        dict(num='3', name='ALERT', kind='output',
             function='Over-temperature alert or data-ready signal; open-drain output, requires a pull-up resistor',
             note=("ROC p.5: 'VI/O SCL, SDA, ALERT and ADD0 0 ... 5.5 V' (no tie to V+). Active low after reset "
                   '(config register POL bit, reset 0 = active low). May be left floating or grounded when unused '
                   '(p.33 section 8.2.1).')),
        dict(num='4', name='ADD0', kind='input',
             function='Address select. Connect to GND, V+, SDA, or SCL (see i2c_addr)'),
        dict(num='5', name='V+', kind='power_in',
             vmin=1.8,
             vmax=5.5,
             quote=('p.5 6.3 Recommended Operating Conditions: "V+ Supply voltage, TA = -55 °C to 150 °C 1.8 3.3 '
                    '5.5 V" and "V+ Supply voltage, TA = -55 °C to 70 °C 1.7 5.5 V"'),
             function='Supply voltage',
             note=('vmin 1.8 V is the full-temperature row; 1.7 V is allowed only for TA <= 70 °C. Power-on-reset '
                   'threshold 1.6 V rising, brownout 1.1 V falling (p.7); 1.5 ms power-up before the first '
                   'conversion (p.12 7.3.1). 0.1 uF bypass recommended (p.35). Nothing stated about sequencing.')),
        dict(num='6', name='SDA', kind='bidir',
             function='Serial data input and open-drain output. Requires a pullup resistor'),
        dict(num='EP', name='Thermal Pad', kind='nc',
             function=('Thermal pad, not connected to the device ground; leave unsoldered for best accuracy, or if '
                       'soldered leave floating or ground it'),
             note=("p.35 section 9: 'The package thermal pad is not connected to the device ground and should be "
                   'left unsoldered for best measurement accuracy. If the thermal pad is soldered, it must be left '
                   "floating or grounded.'")),
    ],
    i2c_addr={
        'GND': 72,
        'V+': 73,
        'SDA': 74,
        'SCL': 75,
        'quote': ('p.21 Table 7-2 Address Pin and Slave Addresses: "1001000x Ground / 1001001x V+ / 1001010x SDA / '
                  '1001011x SCL" (x = R/W bit; 7-bit addresses 0x48, 0x49, 0x4A, 0x4B)'),
    },
    notes=[
        ("ROC p.5: 'VI/O SCL, SDA, ALERT and ADD0 0 ... 5.5 V'; absolute max for those pins -0.3 to 6 V (p.5). The "
         'sheet states no limit tying the I/O voltage to V+, and says nothing about the bus pins while V+ is off.'),
        ("p.33 8.2.1: pull-ups on SDA and ALERT required, recommended 5 kOhm; SCL pull-up needed if the host's SCL "
         "is open-drain. p.34: 'use pullup resistors larger than 2 kΩ' on SDA and ALERT."),
        ("ALERT polarity (p.27 Configuration Register 01h): bit 3 POL, reset 0 = 'Active low', 1 = 'Active high'. "
         'Bit 2 DR/Alert selects alert flags (0, reset) or data-ready (1). Bit 4 T/nA selects alert (0) or therm '
         '(1) mode.'),
        "Accuracy specs in Table 6.5 are with 'Thermal Pad unsoldered (DRV Package)' for the 25-50 °C row.",
    ],
)

# TLV9064: TLV9064IPWR, LCSC C779410
PINS['TLV9064'] = dict(
    part='TLV9064IPWR',
    lcsc='C779410',
    package='TSSOP-14 (PW, outline PW0014A), 5.00 x 4.40 mm body, 0.65 mm pitch, no exposed pad',
    source=('datasheets/tlv9064.pdf, TI SBOS839N (March 2017, revised July 2026); pin figure p.8 Figure 5-13 '
            "'TLV9064 D or PW Package, 14-Pin SOIC or TSSOP (Top View)'; pin table p.8 Table 5-5 Pin Functions: "
            'TLV9064 (SOIC, TSSOP column); ranges p.10 section 6.3 Recommended Operating Conditions; p.13 6.10 '
            'Electrical Characteristics'),
    pins=[
        dict(num='1', name='OUT1', kind='output', function='Output, channel 1'),
        dict(num='2', name='IN1-', kind='input', function='Inverting input, channel 1'),
        dict(num='3', name='IN1+', kind='input', function='Noninverting input, channel 1'),
        dict(num='4', name='V+', kind='power_in',
             vmin=1.8,
             vmax=5.5,
             quote='p.10 6.3 Recommended Operating Conditions: "VS Supply voltage (VS = [V+] – [V–]) 1.8 5.5 V"',
             function='Positive (high) supply',
             note=('Range is the total supply (V+) - (V-); vmin/vmax here assume V- (pin 11) is grounded. Absolute '
                   'max (V+)-(V-) = 6 V (p.10). 0.1 uF bypass close to the supply pins (p.26 8.3). No sequencing '
                   'statement. Inputs are diode-clamped to the rails: an input driven while the part is unpowered '
                   'conducts through the clamp; limit to 10 mA (p.10 note 2, p.26 8.3.1).')),
        dict(num='5', name='IN2+', kind='input', function='Noninverting input, channel 2'),
        dict(num='6', name='IN2-', kind='input', function='Inverting input, channel 2'),
        dict(num='7', name='OUT2', kind='output', function='Output, channel 2'),
        dict(num='8', name='OUT3', kind='output', function='Output, channel 3'),
        dict(num='9', name='IN3-', kind='input', function='Inverting input, channel 3'),
        dict(num='10', name='IN3+', kind='input', function='Noninverting input, channel 3'),
        dict(num='11', name='V-', kind='ground',
             function='Negative (low) supply or ground (for single-supply operation)'),
        dict(num='12', name='IN4+', kind='input', function='Noninverting input, channel 4'),
        dict(num='13', name='IN4-', kind='input', function='Inverting input, channel 4'),
        dict(num='14', name='OUT4', kind='output', function='Output, channel 4'),
    ],
    notes=[
        "Names: the sheet prints a minus sign (IN1–, V–); written here as ASCII '-'.",
        "Kinds input/output follow the sheet's TYPE column (I / O); these are analog op-amp pins.",
        ('Input common-mode range: ROC p.10 "VI Input voltage range (V–) – 0.1 (V+) + 0.1 V"; EC p.13 "VCM '
         'Common-mode voltage range VS = 1.8V to 5.5V (V–) – 0.1 (V+) + 0.1 V". Rail-to-rail input via '
         'complementary pairs; transition region about (V+) - 1.4 V to (V+) - 0.8 V where offset/CMRR/THD degrade '
         '(p.22 7.3.1).'),
        ('Output: ROC "VO Output voltage range V– V+"; EC p.13 "Voltage output swing from supply rails VS = 5.5V, '
         'RL = 10kΩ 20 mV max; RL = 2kΩ 60 mV max". Rail-to-rail output (p.22 7.3.2).'),
        ('Abs max p.10: signal input common-mode (V–) – 0.5 to (V+) + 0.5 V, input current ±10 mA; "Input pins are '
         'diode-clamped to the power-supply rails."'),
        'The TLV9064 (non-S) has no shutdown pins; SHDN rows in the ROC apply to the S variants only.',
    ],
)

# ETC1-1-13: ETC1-1-13TR, LCSC C2834808
PINS['ETC1-1-13'] = dict(
    part='ETC1-1-13TR',
    lcsc='C2834808',
    package=('5-pin SMD transformer, body 3.83 mm (along the pin rows) x 3.94 mm across terminals, 2.75 mm tall; 2 '
             'terminals on one side (1, 2), 3 on the other (5, 4, 3), 1.27 mm terminal pitch; no exposed pad'),
    source=("datasheets/etc1-1-13.pdf, MACOM DS-ETC1-1-13 Rev. V12 (PDF dated 2017-02-06); pin table p.1 'Pin "
            "Configuration'; pin figure p.1 'Functional Schematic' and p.3 'Outline Drawing' TOP view; land "
            "pattern p.3 'Recommended Board Layout / Footprint'; connection p.3 'Application Circuit'"),
    pins=[
        dict(num='1', name='Primary Dot', kind='passive',
             function=('Primary, dotted end. Wired internally to pin 5 (one conductor of the transmission-line '
                       'pair, per the p.1 Functional Schematic). Grounded in the p.3 Application Circuit')),
        dict(num='2', name='Primary', kind='passive',
             function=('Primary. Wired internally to pin 3 (the other conductor, per the p.1 Functional '
                       'Schematic). Unbalanced input in the p.3 Application Circuit')),
        dict(num='3', name='Secondary', kind='passive',
             function=('Secondary. Wired internally to pin 2. Balanced output with pin 5 in the p.3 Application '
                       'Circuit')),
        dict(num='4', name='Not Connected (ground)', kind='nc',
             function=("Not connected internally; the sheet marks it '(ground)' and its recommended layout puts "
                       'this pad in the ground copper: connect to ground'),
             note=('If the symbol pin is no_connect, KiCad ERC will flag the ground net on it; a passive pin type '
                   'may suit the schematic better.')),
        dict(num='5', name='Secondary Dot', kind='passive',
             function=('Secondary, dotted end. Wired internally to pin 1. Balanced output with pin 3 in the p.3 '
                       'Application Circuit')),
    ],
    land_pattern=dict(
        note=('Printed values: 1.40 pad width, 0.76 pad height, 1.27 pitch, 4.83 and 3.30 overall spans. Derived '
              'values: x = +/-(4.83 - 1.40)/2 = +/-1.715 (column centres 3.43 apart, inner gap 2.03); pin 1/2 y = '
              '+/-(3.30 - 0.76)/2 = +/-1.27, which agrees with the printed 1.27 pitch. The drawing gives only one '
              "pad's w and one pad's h, and the pixel sizes show all five pads equal (80 x 44 px at about 57.5 "
              'px/mm). The drawing has no pad numbers. They are assigned from the Outline Drawing TOP view (1 '
              'top-left, 2 bottom-left, 5/4/3 top/mid/bottom right). The GCPW layout picture beside it agrees: '
              'pins 1 and 4 sit in ground copper, pin 2 has the input trace and pins 5 and 3 the output traces, as '
              "in the Application Circuit. Units are not stated for the land pattern; note 3 'Dimensions in mm' is "
              'attached to the Outline Drawing. All values are inch-round (0.190, 0.130, 0.050, 0.030, 0.055 in), '
              'so they read as mm. The layout was drawn for 0.8 mm FR4 GCPW, 0.90 mm line, 0.25 mm gap (note 2).'),
        units='mm',
        origin=('centre of the land pattern; top view (component side); +x toward the 3-pad side (pins 5, 4, 3), '
                '+y toward pins 1 and 5'),
        pads=[
            dict(pad='1', x=-1.715, y=1.27, w=1.4, h=0.76),
            dict(pad='2', x=-1.715, y=-1.27, w=1.4, h=0.76),
            dict(pad='3', x=1.715, y=-1.27, w=1.4, h=0.76),
            dict(pad='4', x=1.715, y=0.0, w=1.4, h=0.76),
            dict(pad='5', x=1.715, y=1.27, w=1.4, h=0.76),
        ],
        source=("p.3 'Recommended Board Layout / Footprint' (a raster drawing). Printed: 4.83 (outer edge to outer "
                'edge across both pad columns), 3.30 (outer edge to outer edge, top pad to bottom pad), 1.27 (pad '
                'centre to centre, pins 5 to 4), 0.76 (pad height, bottom-right pad), 1.40 (pad width, bottom-left '
                'pad)'),
    ),
    outline=dict(
        note=('Read from the p.3 raster Outline Drawing. 2.79 + 2 x 0.51 = 3.81 against 3.94 across terminals in '
              'the TOP view: inside the ±0.2 tolerance, but the two views do not add up exactly. Terminal centres '
              '0.64, 1.91 and 3.18 from the body end give the 1.27 pitch and are symmetric in the 3.83 body.'),
        units='mm',
        tolerance='±0.2 mm unless otherwise noted (note 4)',
        dims={
            'terminal span across the body (TOP view)': 3.94,
            'body length along the pin rows (TOP view)': 3.83,
            'overall height (side view)': 2.75,
            'base/terminal height (side view)': 0.64,
            'body width between terminal columns (BOTTOM view)': 2.79,
            'terminal protrusion beyond body (BOTTOM view)': 0.51,
            'terminal length along the row (BOTTOM view)': 0.76,
            'terminal centres from body end (BOTTOM view)': [0.64, 1.91, 3.18],
        },
    ),
    notes=[
        ("Passive transformer, no supply pins. p.1 'Recommended Maximum Ratings': Input RF Power 250 mW, DC "
         'Current 30 mA, Operating Temperature -55 to +85 °C.'),
        ('DC paths (read from the p.1 Functional Schematic drawing, not stated in text): pin 1 to pin 5, and pin 2 '
         'to pin 3. So any DC on pin 2 appears on pin 3, and the 30 mA DC limit applies.'),
        ('Electrical: 4.5-3000 MHz; insertion loss 1.0 dB max at 4.5-1000 MHz, 2.0 dB at 1000-2000 MHz, 3.5 dB at '
         '2000-3000 MHz; amplitude balance ±1.0 dB, phase balance ±20 deg (p.1).'),
        'Tape: 12 mm wide, 8 mm pitch, 2000 per 330 mm reel, orientation F5 (p.3).',
    ],
)

# QTH-020-01-F-D-DP-A: QTH-020-01-F-D-DP-A-K-TR, LCSC C3654517
PINS['QTH-020-01-F-D-DP-A'] = dict(
    part='QTH-020-01-F-D-DP-A-K-TR',
    lcsc='C3654517',
    package=('Samtec QTH-DP 0.5 mm Q Pairs ground-plane terminal strip, 1 bank, 2 x 20 signal contacts '
             '(differential-pair spacing, every third 0.5 mm position unused) + centre ground-plane blade, -01 '
             'lead style (5.00 mm mated height with QSH-01-DP), -A alignment pins; SMT. Mounted on the BOTTOM side '
             'of the pod'),
    source=('datasheets/Syzygy-Specification-V1p1p1.pdf (SYZYGY Specification Version 1.1.1, Opal Kelly '
            "2017-2023): pin figure p.9 Figure 2 'Carrier and Port Orientation with Pin Numbering'; pinout p.12 "
            "Table 4 'TXR-2 Transceiver pod / port pinout' (p.13 Table 5 for TXR-4); signal descriptions p.14 "
            'Table 6; connector p.16 Table 7; pod drawing p.21 Figure 6; supplies p.24 Table 9, p.25 4.3. '
            'Footprint/symbol: Opal Kelly pcb-templates (commit 0a54cb2, 2022-08-15) '
            'KiCAD/lib/SYZYGY.pretty/QTH-020-01-F-D-DP-A.kicad_mod and KiCAD/lib/SYZYGY.lib SYZYGY_TXR-2 / '
            'SYZYGY_TXR-4. Checked against Samtec datasheets/samtec_qth-xxx-xx-x-d-dp-xx-footprint.pdf '
            '(Recommended PCB Layout for QTH-XXX-XX-X-D-DP-XXX, Rev H, ECN-67636, 2006-11-14) and '
            'datasheets/samtec_qth-xxx-xx-x-d-dp-xx-mkt.pdf (Rev K)'),
    pins=[
        dict(num='0', name='GND', kind='passive',
             function=('Centre ground-plane blade: four footprint pads all numbered 0 (2 x 4.70 x 0.64 mm, 2 x '
                       "2.54 x 0.64 mm); one pin 'GND' (number 0) in the Opal Kelly symbol; the spec calls it the "
                       "'center ground spine' (p.9)"),
             symbol_name='GND'),
        dict(num='1', name='SCL', kind='passive',
             function="C2P: 'I2C clock for SYZYGY DNA'",
             symbol_name='SCL',
             pad=dict(x=-7.25, y=-3.09)),
        dict(num='2', name='+5V', kind='passive',
             function="C2P: 'Fixed 5-V supply, provided by carrier' (+5.0 VDC ±10%, 2 A max per port)",
             symbol_name='5V',
             pad=dict(x=-7.25, y=3.09)),
        dict(num='3', name='SDA', kind='passive',
             function="C2P: 'I2C data for SYZYGY DNA'",
             symbol_name='SDA',
             pad=dict(x=-6.75, y=-3.09)),
        dict(num='4', name='R_GA', kind='passive',
             function="C2P: 'Geographical address resistor' (carrier pull-down; pod pull-up, read by the MCU ADC)",
             symbol_name='R_GA',
             pad=dict(x=-6.75, y=3.09)),
        dict(num='5', name='RX0P', kind='passive',
             function=("P2C: transceiver RX pair (pod drives, host receives); 'Peripherals should connect unused "
                       "pins to ground.'"),
             symbol_name='RX0p',
             pad=dict(x=-5.75, y=-3.09)),
        dict(num='6', name='TX0P', kind='passive',
             function=("C2P: transceiver TX pair (host drives, pod receives); 'Peripherals should leave these pins "
                       "unconnected if not used.'"),
             symbol_name='TX0p',
             pad=dict(x=-5.75, y=3.09)),
        dict(num='7', name='RX0N', kind='passive',
             function=("P2C: transceiver RX pair (pod drives, host receives); 'Peripherals should connect unused "
                       "pins to ground.'"),
             symbol_name='RX0n',
             pad=dict(x=-5.25, y=-3.09)),
        dict(num='8', name='TX0N', kind='passive',
             function=("C2P: transceiver TX pair (host drives, pod receives); 'Peripherals should leave these pins "
                       "unconnected if not used.'"),
             symbol_name='TX0n',
             pad=dict(x=-5.25, y=3.09)),
        dict(num='9', name='RX1P', kind='passive',
             function=("P2C: transceiver RX pair (pod drives, host receives); 'Peripherals should connect unused "
                       "pins to ground.'"),
             symbol_name='RX1p',
             pad=dict(x=-4.25, y=-3.09)),
        dict(num='10', name='TX1P', kind='passive',
             function=("C2P: transceiver TX pair (host drives, pod receives); 'Peripherals should leave these pins "
                       "unconnected if not used.'"),
             symbol_name='TX1p',
             pad=dict(x=-4.25, y=3.09)),
        dict(num='11', name='RX1N', kind='passive',
             function=("P2C: transceiver RX pair (pod drives, host receives); 'Peripherals should connect unused "
                       "pins to ground.'"),
             symbol_name='RX1n',
             pad=dict(x=-3.75, y=-3.09)),
        dict(num='12', name='TX1N', kind='passive',
             function=("C2P: transceiver TX pair (host drives, pod receives); 'Peripherals should leave these pins "
                       "unconnected if not used.'"),
             symbol_name='TX1n',
             pad=dict(x=-3.75, y=3.09)),
        dict(num='13', name='REFCLKP', kind='passive',
             function="P2C: 'Transceiver reference clock' (pod provides it to the host)",
             symbol_name='REFCLKp',
             pad=dict(x=-2.75, y=-3.09)),
        dict(num='14', name='S0', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S0',
             pad=dict(x=-2.75, y=3.09)),
        dict(num='15', name='REFCLKN', kind='passive',
             function="P2C: 'Transceiver reference clock' (pod provides it to the host)",
             symbol_name='REFCLKn',
             pad=dict(x=-2.25, y=-3.09)),
        dict(num='16', name='S1', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S1',
             pad=dict(x=-2.25, y=3.09)),
        dict(num='17', name='S2', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S2',
             pad=dict(x=-1.25, y=-3.09)),
        dict(num='18', name='S3', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S3',
             pad=dict(x=-1.25, y=3.09)),
        dict(num='19', name='S4', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S4',
             pad=dict(x=-0.75, y=-3.09)),
        dict(num='20', name='S5', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S5',
             pad=dict(x=-0.75, y=3.09)),
        dict(num='21', name='S6', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S6',
             pad=dict(x=0.25, y=-3.09)),
        dict(num='22', name='S7', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S7',
             pad=dict(x=0.25, y=3.09)),
        dict(num='23', name='S8', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S8',
             pad=dict(x=0.75, y=-3.09)),
        dict(num='24', name='S9', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S9',
             pad=dict(x=0.75, y=3.09)),
        dict(num='25', name='S10', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S10',
             pad=dict(x=1.75, y=-3.09)),
        dict(num='26', name='S11', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S11',
             pad=dict(x=1.75, y=3.09)),
        dict(num='27', name='S12', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S12',
             pad=dict(x=2.25, y=-3.09)),
        dict(num='28', name='S13', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S13',
             pad=dict(x=2.25, y=3.09)),
        dict(num='29', name='S14', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S14',
             pad=dict(x=3.25, y=-3.09)),
        dict(num='30', name='S15', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S15',
             pad=dict(x=3.25, y=3.09)),
        dict(num='31', name='S16', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S16',
             pad=dict(x=3.75, y=-3.09)),
        dict(num='32', name='S17', kind='passive',
             function="BIDIR: 'Single-ended I/O' (VIO levels)",
             symbol_name='S17',
             pad=dict(x=3.75, y=3.09)),
        dict(num='33', name='P2C_CLKP', kind='passive',
             function="P2C: 'Differential clock pair provided by pod to carrier'",
             symbol_name='P2C_CLKp',
             pad=dict(x=4.75, y=-3.09)),
        dict(num='34', name='C2P_CLKP', kind='passive',
             function="C2P: 'Differential clock pair provided by carrier to pod'",
             symbol_name='C2P_CLKp',
             pad=dict(x=4.75, y=3.09)),
        dict(num='35', name='P2C_CLKN', kind='passive',
             function="P2C: 'Differential clock pair provided by pod to carrier'",
             symbol_name='P2C_CLKn',
             pad=dict(x=5.25, y=-3.09)),
        dict(num='36', name='C2P_CLKN', kind='passive',
             function="C2P: 'Differential clock pair provided by carrier to pod'",
             symbol_name='C2P_CLKn',
             pad=dict(x=5.25, y=3.09)),
        dict(num='37', name='RSVD', kind='passive',
             function="'Reserved for future use'",
             symbol_name='RSVD',
             pad=dict(x=6.25, y=-3.09)),
        dict(num='38', name='RSVD', kind='passive',
             function="'Reserved for future use'",
             symbol_name='RSVD',
             pad=dict(x=6.25, y=3.09)),
        dict(num='39', name='VIO1', kind='passive',
             function="C2P: 'I/O supply, provided by carrier' (VIO; set by SmartVIO, ±5%, 2 A max per port)",
             symbol_name='VIO',
             pad=dict(x=6.75, y=-3.09)),
        dict(num='40', name='+3.3V', kind='passive',
             function="C2P: 'Fixed 3.3-V supply, provided by carrier' (+3.3 VDC ±5%, 2 A max per port)",
             symbol_name='+3.3V',
             pad=dict(x=6.75, y=3.09)),
    ],
    footprint=dict(
        file='datasheets/syzygy-github/pcb-templates/KiCAD/lib/SYZYGY.pretty/QTH-020-01-F-D-DP-A.kicad_mod',
        symbol_file=('datasheets/syzygy-github/pcb-templates/KiCAD/lib/SYZYGY.lib (legacy; symbols SYZYGY_TXR-2 '
                     'and SYZYGY_TXR-4, docs in SYZYGY.dcm). The TXR template schematic '
                     'KiCAD/SZG-TEMPLATE-TXR/SZG-TEMPLATE-TXR.kicad_sch uses SYZYGY:SYZYGY_TXR-4 (embedded copy '
                     'identical)'),
        model3d='datasheets/syzygy-github/pcb-templates/KiCAD/3D/QTH-020-01-F-D-DP-A.stp',
        coords=('footprint-library coordinates in mm, KiCad convention (+y down), front-side view; pin x/y are in '
                "each pin's pad=dict"),
        signal_pads=('40 SMD pads 0.30 x 1.45 mm. Odd pins 1..39 at y = -3.09, even pins 2..40 at y = +3.09; pins '
                     '2k-1 and 2k share x. x = -7.25, -6.75, -5.75, -5.25, ... 6.25, 6.75: 0.50 mm inside a pair, '
                     '1.50 mm pair to pair (every third 0.5 mm position empty). Pin 1 at (-7.25, -3.09). The pin '
                     'field is offset 0.25 mm toward pin 1 (first pin 7.25 from the bank centre, last 6.75), as '
                     "Samtec's drawing has it (17.25 / 16.75 from the centre of two banks)"),
        ground_pads=[
            dict(pad='0', x=-8.44, y=0.0, w=2.54, h=0.64),
            dict(pad='0', x=-3.17, y=0.0, w=4.7, h=0.64),
            dict(pad='0', x=3.18, y=0.0, w=4.7, h=0.64),
            dict(pad='0', x=8.44, y=0.0, w=2.54, h=0.64),
        ],
        holes=[
            dict(name='', kind='NPTH', x=-9.24, y=-2.03, drill=1.02, use='-A alignment pin'),
            dict(name='', kind='NPTH', x=9.24, y=-2.03, drill=1.02, use='-A alignment pin'),
            dict(
                name='MH',
                kind='PTH',
                x=-10.845,
                y=-0.5,
                drill=0.8,
                pad=1.2,
                use="not in Samtec's layout; no net in the template PCB",
            ),
            dict(
                name='MH',
                kind='PTH',
                x=10.845,
                y=-0.5,
                drill=0.8,
                pad=1.2,
                use="not in Samtec's layout; no net in the template PCB",
            ),
        ],
        samtec_check=('Samtec Recommended PCB Layout QTH-XXX-XX-X-D-DP-XXX Rev H agrees on signal pads .0120[0.30] '
                      'x .0570[1.45], pitch .0197[0.50], row offset .1215[3.09], ground pads .0250[0.64] high, '
                      ".1850[4.70] and .1000[2.54] long 'TYP-2 PLCS PER BANK', ground-pad spacing .2500[6.35] and "
                      '.2075[5.27], first pin .0783[1.99] and last pin .0978[2.48] from the -A holes, -A holes '
                      '.0400[1.02] NPTH at (banks x 20.00 - 1.52)/2 = 9.24 from centre and .0800[2.03] off the '
                      'centreline on the 01 side. Template ground pads at -3.17 / +3.18 are 0.005 mm off the '
                      "drawing's +/-3.175."),
        on_board=('The pod mounts the connector on B.Cu: SZG-TEMPLATE-TXR.kicad_pcb places it at (142.40032, '
                  '65.81) on a 50 x 70 mm board whose carrier-side edge is y = 58.8. Connector centre 7.00 mm from '
                  "that edge and 25.00 mm (pod centre) from the side, as spec Figure 6 shows (alignment hole 'Pin "
                  "1' marker at 15.76 / 9.03 = 25.00 - 9.24 / 7.00 + 2.03). Flipped to the back, pin 1 sits at x = "
                  "-7.25 (left in the spec's top-down view), on the row nearer the pod body. This matches spec "
                  'Figure 2 (odd pins 1..39 on the pod side, even 2..40 on the carrier side).'),
    ),
    variants={
        'TXR-4 (spec Table 5, p.13) pins 25-32': {
            '25': 'RX3P',
            '26': 'TX3P',
            '27': 'RX3N',
            '28': 'TX3N',
            '29': 'RX2P',
            '30': 'TX2P',
            '31': 'RX2N',
            '32': 'TX2N',
        },
        'note': ("This pod is TXR-2 (README: Brain-1 Port B, TXR-2), so the names above are Table 4's. Pins 1-24 "
                 'and 33-40 are the same in both tables.'),
        'orderable': ("Samtec option list (mkt print Rev K p.1): '-A: ALIGNMENT PINS'; '-K: POLYAMIDE FILM (USE "
                      "K-500-300) (AVAILABLE ON -01 THRU -04 & -09 ONLY)'; '-TR: TAPE & REEL (60 POS MAX)'. -K and "
                      '-TR are a pick-and-place film and packaging: the footprint drawing covers '
                      "'QTH-XXX-XX-X-D-DP-XXX', so QTH-020-01-F-D-DP-A-K-TR uses the same land pattern as "
                      'QTH-020-01-F-D-DP-A.'),
    },
    notes=[
        ("Directions are relative to the carrier: 'All mentions of transmit (TX) and receive (RX) are relative to "
         "the host (i.e. carrier).' (p.9). So TXnP/N are inputs to the pod and RXnP/N and REFCLKP/N are pod "
         'outputs.'),
        ("Power pins (Table 9 p.24): '5V supply voltage +5.0 VDC ±10%'; '3.3V supply voltage +3.3 VDC ±5%'; 'VIO "
         "supply voltage Adjustable in 10 mV steps ... ±5% for all voltages', 'recommended that carriers support a "
         "VIO range of at least 1.2V - 3.3V'. 'A pod is permitted to draw a maximum of 2 A from any power supply "
         "voltage.'"),
        ("Sequencing (p.25 4.3), carrier side: 5V on; 3.3V with or after 5V; 'After 3.3V is within required "
         "regulation, the SmartVIO controller waits at least 100 ms and then queries all connected pods'; then VIO "
         "enabled. Pod rule (p.14 2.5): 'A pod shall not output any signals to the carrier until the VIO supply "
         'has been enabled. All pod outputs (including single-ended, differential, clock, and transceiver) must '
         'remain at 0 V or in a high-impedance state until VIO has reached a "good" state as determined by the '
         "pod.' That covers RXnP/N, REFCLKP/N, P2C_CLK and S pins."),
        ("Unused lanes (Table 6): RX 'Peripherals should connect unused pins to ground.'; TX 'Peripherals should "
         "leave these pins unconnected if not used.' 'Carriers must not include AC-coupling on transceiver lines "
         "... Peripherals shall provide AC-coupling, as appropriate.'"),
        ("Names: Table 4/5 print pin 39 as 'VIO1'; Table 6 and the Opal Kelly symbol call it 'VIO'. The symbol "
         "spells pairs with lower-case p/n (RX0p) and pin 2 '5V' where the table has '+5V'. Every pin number "
         'agrees between the symbol (TXR-2 and TXR-4) and Tables 4/5, which I checked by script. The symbol types '
         "5V, VIO and +3.3V as power_out (legacy 'w'), everything else passive, and adds pin 0 GND for the blade."),
    ],
)

# 74LVC1G17: SN74LVC1G17DCKR, LCSC C10425
PINS['74LVC1G17'] = dict(
    part='SN74LVC1G17DCKR',
    lcsc='C10425',
    package='SC-70-5 (TI DCK), 0.65 mm pitch',
    source=("datasheets/sn74lvc1g17.pdf, TI SCES351Y (July 2001, revised October 2025); pin figure p.3 'DCK "
            "PACKAGE (TOP VIEW)'; pin table p.3 'Pin Functions' (DBV, DCK, DRL, DPW column); range p.5 5.3 "
            "'Recommended Operating Conditions'"),
    pins=[
        dict(num='1', name='NC', kind='nc', function="Not connected ('N.C. - No internal connection')"),
        dict(num='2', name='A', kind='input', function='Input (Schmitt trigger)'),
        dict(num='3', name='GND', kind='ground', function='Ground'),
        dict(num='4', name='Y', kind='output', function='Output, Y = A (push-pull)'),
        dict(num='5', name='VCC', kind='power_in',
             vmin=1.65,
             vmax=5.5,
             quote=('p.5 5.3 Recommended Operating Conditions: "VCC Supply voltage Operating 1.65 5.5 V; Data '
                    'retention only 1.5"'),
             function='Power terminal',
             note=("Ioff: 'The SN74LVC1G17 is fully specified for partial-power-down applications using Ioff. The "
                   'Ioff circuitry disables the outputs, preventing damaging current backflow through the device '
                   "when the device is powered down.' (p.10); 'Ioff feature allows voltages on the inputs and "
                   "outputs when VCC is 0V'. ROC VI 0 to 5.5 V (independent of VCC); VO 0 to VCC. No sequencing "
                   'rule.')),
    ],
    notes=[
        ('LCSC C10425 (TI SN74LVC1G17DCKR) showed 0 stock on 2026-11-22. In-stock TI alternative in SC-70-5: '
         'SN74LVC1G17QDCKRQ1, C205900 (30k stock, automotive grade, separate data sheet not transcribed here). '
         'C19829631 is a TECH PUBLIC part sold under the same number in SOT-353.'),
        ("ROC note (1): 'All unused inputs of the device must be held at VCC or GND to ensure proper device "
         "operation.'"),
        'IOH/IOL (ROC): -4/4 mA at 1.65 V, -8/8 at 2.3 V, -16/16 and -24/24 at 3 V, -32/32 at 4.5 V.',
    ],
)

# 74LVC1G08: SN74LVC1G08DCKR, LCSC C7832
PINS['74LVC1G08'] = dict(
    part='SN74LVC1G08DCKR',
    lcsc='C7832',
    package='SC-70-5 (TI DCK), 0.65 mm pitch',
    source=("datasheets/sn74lvc1g08.pdf, TI SCES217AA (April 1999, revised August 2026); pin figure p.3 'DCK "
            "PACKAGE (TOP VIEW)'; pin table p.3 'Pin Functions' (DBV, DCK, DRL, YZP column); range p.5 5.3 "
            "'Recommended Operating Conditions'"),
    pins=[
        dict(num='1', name='A', kind='input', function='Input'),
        dict(num='2', name='B', kind='input', function='Input'),
        dict(num='3', name='GND', kind='ground', function='Ground'),
        dict(num='4', name='Y', kind='output', function='Output, Y = A AND B (push-pull)'),
        dict(num='5', name='VCC', kind='power_in',
             vmin=1.65,
             vmax=5.5,
             quote=('p.5 5.3 Recommended Operating Conditions: "VCC Supply voltage Operating 1.65 5.5 V; Data '
                    'retention only 1.5"'),
             function='Power pin',
             note=("7.3.2 Partial Power Down (Ioff): 'This device includes circuitry to disable all outputs when "
                   'the supply pin is held at 0V. When disabled, the outputs neither source nor sink current, '
                   "regardless of the input voltages.' ROC VI 0 to 5.5 V (independent of VCC); VO 0 to VCC. No "
                   'sequencing rule.')),
    ],
    notes=[
        ('LCSC C7832 = TI SN74LVC1G08DCKR, SC-70-5, 207,077 in stock (JLCPCB parts API, 2026-11-22). C19829629 is '
         'a TECH PUBLIC part sold under the same number in SOT-353.'),
        ('VIH/VIL (ROC): VCC 3-3.6 V: VIH 2 V min, VIL 0.8 V max; 2.3-2.7 V: 1.7 / 0.7 V; 1.65-1.95 V: 0.65 x VCC '
         '/ 0.35 x VCC; 4.5-5.5 V: 0.7 x VCC / 0.3 x VCC.'),
        'Input transition rate (ROC): 10 ns/V max at 3.3 V +/- 0.3 V; 20 ns/V at 1.8 V and 2.5 V.',
    ],
)


def check(pins=PINS):
    """Return a list of schema problems (empty when every table is well formed)."""
    errs = []
    for key, part in pins.items():
        nums = [p["num"] for p in part["pins"]]
        errs += ["%s: duplicate pin %s" % (key, n) for n in sorted(set(nums)) if nums.count(n) > 1]
        for p in part["pins"]:
            tag = "%s pin %s" % (key, p.get("num"))
            if p.get("kind") not in KINDS:
                errs.append("%s: bad kind %r" % (tag, p.get("kind")))
            if not p.get("name") or not p.get("function"):
                errs.append("%s: missing name or function" % tag)
            if p.get("kind") == "power_in" and not (p.get("quote") and "vmin" in p and "vmax" in p and p["vmin"] < p["vmax"]):
                errs.append("%s: power_in needs vmin < vmax and a quote" % tag)
    return errs


PINS['PE4259'] = dict(
    part='PE4259-63',
    lcsc='C470892',
    package='SC-70-6 (pSemi), 0.65 mm pitch',
    source=("datasheets/pe4259.pdf (txt/pe4259.txt): Table 7 'Pin descriptions' (lines 347-379), Table 5 'Single-pin "
            "control logic truth table' (lines 186-195), Table 2 'Operating conditions' (lines 80-93)"),
    pins=[
        dict(num='1', name='RF1', kind='passive', function='RF port 1 (the high band here); must be DC blocked or at 0 VDC'),
        dict(num='2', name='GND', kind='ground', function='Ground: traces short to the ground plane'),
        dict(num='3', name='RF2', kind='passive', function='RF port 2 (the low band here); must be DC blocked or at 0 VDC'),
        dict(num='4', name='CTRL', kind='input', function='Control, CMOS: high = RFC to RF1, low = RFC to RF2 (single-pin mode)',
             vmin=-0.3, vmax=3.6, quote='Table 1: "Voltage on any DC input VI -0.3 VDD + 0.3 V"'),
        dict(num='5', name='RFC', kind='passive', function='RF common port; must be DC blocked or at 0 VDC'),
        dict(num='6', name='VDD', kind='power_in', function='Single-pin control mode: the nominal 3 V supply',
             vmin=1.8, vmax=3.3, quote='Table 2: "Power supply voltage, VDD 1.8 3.0 3.3 V"'),
    ],
    notes=['RF pins 1, 3 and 5 must be DC blocked with an external series capacitor or held at 0 VDC (Table 7 note).',
           'Single-pin control mode: pin 6 is VDD (3 V nominal), pin 4 is CTRL.'],
)

PINS['74LVC2G14'] = dict(
    part='SN74LVC2G14DCKR',
    lcsc='C37361',
    package='SC-70-6 (TI DCK), 0.65 mm pitch',
    source=("datasheets/sn74lvc2g14.pdf, TI SCES200P (April 1999, revised November 2026): Figure 4-1 'DCK, DBV Package' "
            "and the Pin Functions table (txt lines 89-124); Recommended Operating Conditions (txt lines 171-177)"),
    pins=[
        dict(num='1', name='1A', kind='input', function='Input, channel 1 (Schmitt)', vmin=0.0, vmax=5.5,
             quote='Recommended Operating Conditions: "VI Input voltage 0 5.5 V"'),
        dict(num='2', name='GND', kind='ground', function='Ground'),
        dict(num='3', name='2A', kind='input', function='Input, channel 2 (Schmitt)', vmin=0.0, vmax=5.5,
             quote='Recommended Operating Conditions: "VI Input voltage 0 5.5 V"'),
        dict(num='4', name='2Y', kind='output', function='Output, channel 2: Y = not A'),
        dict(num='5', name='VCC', kind='power_in', function='Supply', vmin=1.65, vmax=5.5,
             quote='Recommended Operating Conditions: "VCC Supply voltage Operating 1.65 5.5 V"'),
        dict(num='6', name='1Y', kind='output', function='Output, channel 1: Y = not A'),
    ],
    notes=['Inputs take up to 5.5 V at any VCC: the pMCU\'s 3.3 V drives it on +2V5_CML.'],
)

PINS['ADRF5040'] = dict(
    part='ADRF5040BCPZ-R7',
    lcsc='C481900',
    package='LFCSP-24 4 x 4 mm (CP-24-16), 0.5 mm pitch, exposed pad',
    source=("datasheets/adrf5040.pdf, ADI Rev. B (txt datasheets/txt/adrf5040.txt): Figure 5 / Table 5 'Pin Function "
            "Descriptions' (lines 285-317), Table 1 recommended operating conditions (lines 136-145), Table 2 digital control "
            "(lines 152-160), Table 6 truth table (lines 321-327), Theory of Operation (lines 689-700)"),
    pins=[dict(num=n, name='GND', kind='ground', function='Ground (RF/dc ground of the PCB)')
          for n in ('1', '2', '4', '5', '6', '7', '9', '10', '12', '13', '18', '19', '21', '22', '24')] + [
        dict(num='3', name='RFC', kind='passive', function='RF common port, dc-coupled, 50 ohm: 0 V dc or a dc block'),
        dict(num='8', name='RF4', kind='passive', function='RF4 port (V1 high, V2 high), dc-coupled, 50 ohm'),
        dict(num='11', name='RF3', kind='passive', function='RF3 port (V1 low, V2 high), dc-coupled, 50 ohm'),
        dict(num='20', name='RF2', kind='passive', function='RF2 port (V1 high, V2 low), dc-coupled, 50 ohm'),
        dict(num='23', name='RF1', kind='passive', function='RF1 port (V1 low, V2 low), dc-coupled, 50 ohm'),
        dict(num='14', name='VNEG', kind='power_in', function="Negative supply (the data sheet's VSS; renamed so KiCad's ERC "
             "does not take it for a ground pin)", vmin=-3.6, vmax=-3.0,
             quote='Table 1: "Negative Supply Voltage (VSS) -3.6 -3.0 V"'),
        dict(num='15', name='V2', kind='input', function='Control input 2 (Table 6)', vmin=0.0, vmax=3.6,
             quote='Table 1: "Control Voltage (V1, V2) Range 0 VDD V"; only after VDD is up (Theory of Operation)'),
        dict(num='16', name='V1', kind='input', function='Control input 1 (Table 6)', vmin=0.0, vmax=3.6,
             quote='Table 1: "Control Voltage (V1, V2) Range 0 VDD V"'),
        dict(num='17', name='VDD', kind='power_in', function='Positive supply', vmin=3.0, vmax=3.6,
             quote='Table 1: "Positive Supply Voltage (VDD) 3.0 3.6 V"'),
        dict(num='EP', name='EPAD', kind='ground', function='Exposed pad: RF/dc ground'),
    ],
    notes=['Truth table (Table 6): V1 V2 = L L: RFC-RF1; H L: RF2; L H: RF3; H H: RF4.  Inverting both bits maps RF1<->RF4, '
           'RF2<->RF3: the outgoing switch, turned 180 degrees from the incoming one, takes the inverse code.',
           'V1 and V2 only after VDD is up (Theory of Operation): VDD and the control lines share +3V3.',
           'Nonreflective: an unselected port is terminated in 50 ohm inside the switch.'],
)

PINS['LM2776'] = dict(
    part='LM2776DBVR',
    lcsc='C69527',
    package='SOT-23-6 (TI DBV)',
    source=("datasheets/lm2776.pdf, TI (txt datasheets/txt/lm2776.txt): Pin Functions (lines 143-154); Recommended Operating "
            "Conditions (line 198); electrical characteristics conditions CIN = COUT = 2.2 uF, C1 = 1 uF (line 227)"),
    pins=[
        dict(num='1', name='VOUT', kind='power_out', function='Negative voltage output (-VIN, unregulated)'),
        dict(num='2', name='GND', kind='ground', function='Power supply ground input'),
        dict(num='3', name='VIN', kind='power_in', function='Power supply positive voltage input', vmin=2.7, vmax=5.5,
             quote='Recommended Operating Conditions: "Input voltage 2.7 5.5 V"'),
        dict(num='4', name='EN', kind='input', function='Enable: high for normal operation', vmin=0.0, vmax=5.5),
        dict(num='5', name='C1+', kind='passive', function='Charge-pump capacitor, positive terminal'),
        dict(num='6', name='C1-', kind='passive', function='Charge-pump capacitor, negative terminal'),
    ],
    notes=['-3.3 V for the ADRF5040s (4 x 100 uA max): VOUT = -VIN less 2.5 ohm x load; an RC after it.'],
)

PINS['INA3221'] = dict(
    part='INA3221AIRGVR',
    lcsc='C181255',
    package='VQFN-16 4 x 4 mm (TI RGV), 0.65 mm pitch, thermal pad',
    source=("datasheets/ina3221.pdf (txt datasheets/txt/ina3221.txt): Table 5-1 Pin Functions (lines 145-176); Recommended "
            "Operating Conditions line 224; common-mode range line 189; bus voltage line 256"),
    pins=[
        dict(num='1', name='IN-3', kind='input', function='Channel 3 shunt, load side; bus voltage is measured here', vmin=-0.3, vmax=26.0),
        dict(num='2', name='IN+3', kind='input', function='Channel 3 shunt, supply side', vmin=-0.3, vmax=26.0),
        dict(num='3', name='GND', kind='ground', function='Ground'),
        dict(num='4', name='VS', kind='power_in', function='Supply, 2.7-5.5 V', vmin=2.7, vmax=5.5,
             quote='Recommended Operating Conditions: "Operating supply voltage 2.7 5.5 V"'),
        dict(num='5', name='A0', kind='input', function='Address: GND 0x40, VS 0x41, SDA 0x42, SCL 0x43'),
        dict(num='6', name='SCL', kind='input', function='Serial clock, open drain'),
        dict(num='7', name='SDA', kind='bidir', function='Serial data, open drain'),
        dict(num='8', name='Warning', kind='output', function='Averaged-measurement warning alert, open drain'),
        dict(num='9', name='Critical', kind='output', function='Conversion-triggered critical alert, open drain'),
        dict(num='10', name='PV', kind='output', function='Power-valid alert, open drain'),
        dict(num='11', name='IN-1', kind='input', function='Channel 1 shunt, load side; bus voltage is measured here', vmin=-0.3, vmax=26.0),
        dict(num='12', name='IN+1', kind='input', function='Channel 1 shunt, supply side', vmin=-0.3, vmax=26.0),
        dict(num='13', name='TC', kind='output', function='Timing-control alert, open drain'),
        dict(num='14', name='IN-2', kind='input', function='Channel 2 shunt, load side; bus voltage is measured here', vmin=-0.3, vmax=26.0),
        dict(num='15', name='IN+2', kind='input', function='Channel 2 shunt, supply side', vmin=-0.3, vmax=26.0),
        dict(num='16', name='VPU', kind='input', function="Pull-up supply for the power-valid circuit (unused here: to VS)"),
        dict(num='EP', name='EPAD', kind='passive', function='Thermal pad: to ground or floating (Table 5-1)'),
    ],
    notes=['Three channels of shunt and bus voltage on I2C (0x40-0x43 by A0); 40 uV shunt and 8 mV bus LSBs.'],
)

PINS['TMP1075'] = dict(
    part='TMP1075DGKR',
    lcsc='C2864807',
    package='VSSOP-8 3 x 3 mm (TI DGK), 0.65 mm pitch',
    source=("datasheets/tmp1075.pdf (txt datasheets/txt/tmp1075.txt): Table 5-1 Pin Functions (lines 206-220); Recommended "
            "Operating Conditions line 270; address Table 7-2 (lines 795-812)"),
    pins=[
        dict(num='1', name='SDA', kind='bidir', function='Serial data, open drain'),
        dict(num='2', name='SCL', kind='input', function='Serial clock'),
        dict(num='3', name='ALERT', kind='output', function='Over-temperature alert, open drain'),
        dict(num='4', name='GND', kind='ground', function='Ground'),
        dict(num='5', name='A2', kind='input', function='Address select A2: GND or V+'),
        dict(num='6', name='A1', kind='input', function='Address select A1: GND, V+, SDA or SCL'),
        dict(num='7', name='A0', kind='input', function='Address select A0: GND, V+, SDA or SCL'),
        dict(num='8', name='V+', kind='power_in', function='Supply, 1.7-5.5 V', vmin=1.7, vmax=5.5,
             quote='Recommended Operating Conditions: "Supply voltage TMP1075 1.7 5.5 V"'),
    ],
    notes=['A2 A1 A0 = 1 x x: 0x4C-0x4F, clear of the TMP117s (0x48-0x4B) and the INA3221s (0x40, 0x41).'],
)


# ======================================================================================================================
# Rev B parts (2026-11-23; docs/research/REVB_PARTS.md).  Data sheets in datasheets/consigned/, datasheets/revb/,
# datasheets/notch_parts/; text copies in datasheets/txt/.
#
# Two exceptions to the "num is the data sheet's pin number" rule above, both for passive RF parts whose footprint
# gen/footprints.py draws: the two-port filters (Filter2: IN 1, OUT 2, every ground pad 3) and the B8666 (its seven
# ground pads all numbered 2).  For those, `ds_pins` gives the data sheet's numbers behind each footprint pad.
# ======================================================================================================================

_PE42540_GND = ('1', '3', '4', '5', '6', '8', '9', '10', '11', '12', '14', '15', '16', '17', '19', '20', '21', '22',
                '24', '25', '26', '28', '32')

PINS['PE42540'] = dict(
    part='PE42540G-Z',
    lcsc=None,
    package='LGA-32 5 x 5 mm (pSemi), 0.5 mm pitch, exposed ground pad 3.08 x 3.08 mm (land pattern)',
    source=("datasheets/consigned/pe42540.pdf, pSemi DOC-77985-6.01 (07/2026) (txt datasheets/txt/pe42540.txt): Figure 21 "
            "and Table 7 'Pin descriptions' (lines 460-501), Table 2 'Operating conditions' (lines 115-162), Table 5 'Truth "
            "table' (lines 275-289), Figure 22 package drawing and recommended land pattern (page 14)"),
    pins=[dict(num=n, name='GND', kind='ground', function='Ground') for n in _PE42540_GND] + [
        dict(num='2', name='RF4', kind='passive', function='RF port 4 (V1 1, V2 1); DC block or 0 V dc'),
        dict(num='7', name='RF2', kind='passive', function='RF port 2 (V1 1, V2 0); DC block or 0 V dc'),
        dict(num='13', name='RFC', kind='passive', function='RF common; DC block or 0 V dc'),
        dict(num='18', name='RF1', kind='passive', function='RF port 1 (V1 0, V2 0); DC block or 0 V dc'),
        dict(num='23', name='RF3', kind='passive', function='RF port 3 (V1 0, V2 1); DC block or 0 V dc'),
        dict(num='27', name='VDD', kind='power_in', function='Supply voltage', vmin=3.0, vmax=3.55,
             quote='Table 2: "Supply voltage, VDD 3.0 3.3 3.55 V"',
             note='Abs max 4 V (Table 1). IDD 90 uA typ, 160 uA max at 85 C with the internal generator.'),
        dict(num='29', name='V1', kind='input', function='Switch control input, CMOS (Table 5)', vmin=0.0, vmax=3.55,
             quote='Table 2: "Control voltage high (V1, V2) 1.2 1.5 VDD V"; "Control voltage low (V1, V2) 0 0 0.4 V"',
             note='VIH 1.2 V min: 1.8 V logic drives it. Not above VDD. No sequencing rule is stated.'),
        dict(num='30', name='V2', kind='input', function='Switch control input, CMOS (Table 5)', vmin=0.0, vmax=3.55,
             quote='Table 2: "Control voltage high (V1, V2) 1.2 1.5 VDD V"'),
        dict(num='31', name='VSS_EXT', kind='input',
             function=('External VSS: GND enables the internal negative voltage generator; -VDD (-3.0 to -3.6 V) '
                       'bypasses it for the lowest spurs'),
             note=('Table 7 note 2: "To enable the internal negative voltage generator, connect VSS_EXT (pin 31) to GND." '
                   'With it grounded the spurious level is -159 dBm/Hz typ and the switching rate is limited to 25 kHz.')),
        dict(num='EP', name='GND', kind='ground', function='Exposed pad. Ground for proper operation.'),
    ],
    truth_table={'RF1': (0, 0), 'RF2': (1, 0), 'RF3': (0, 1), 'RF4': (1, 1)},
    notes=['Truth table (Table 5), V1 V2: 0 0 RF1; 1 0 RF2; 0 1 RF3; 1 1 RF4: the ADRF5040\'s.',
           ('Throws two a side: RF4 (pin 2) and RF2 (7) on the pin-1 side, RF3 (23) and RF1 (18) opposite, RFC (13) between '
            'them, the controls (27-31) opposite RFC.  Two switches facing each other across a bank pair without crossing '
            'as RF1<->RF2 and RF3<->RF4: invert V1 only and share V2 (the ADRF5040 inverted both).'),
           'Absorptive: an unselected port is terminated in 50 ohm (20 dBm max into the termination).',
           'Settling to 0.05 dB 14-45 us; switching 5-8 us; 25 kHz maximum rate with the internal generator.',
           'Order code PE42540G-Z (Green LGA-32, 3000/reel).  Not stocked at JLCPCB (C17553633, 0): consigned.'],
)

PINS['ADL5904'] = dict(
    part='ADL5904ACPZN-R7',
    lcsc=None,
    package='LFCSP-16 3 x 3 mm (ADI CP-16-22), 0.5 mm pitch, exposed pad 1.6 x 1.6 mm',
    source=("datasheets/consigned/adl5904.pdf, ADI Rev. B (txt datasheets/txt/adl5904.txt): Figure 2 and Table 4 'Pin "
            "Function Descriptions' (lines 393-449), Table 1 specifications (lines 84-352), outline Figure 55 (page 27)"),
    pins=[
        dict(num='1', name='RFIN', kind='input',
             function=('RF input, dc-coupled, not matched: an 82.5 ohm shunt resistor and a 0.47 uF coupling capacitor give '
                       'a broadband 50 ohm match')),
        dict(num='2', name='DNC', kind='nc', function='Do not connect'),
        dict(num='3', name='VCAL', kind='output', function='Threshold calibration output, 750 mV with no RF'),
        dict(num='4', name='DECL', kind='analog', function='Internal decoupling: 4.02 ohm in series with 100 nF to ground'),
        dict(num='5', name='VPOS', kind='power_in', function='Supply; decouple at pin 5', vmin=3.15, vmax=3.45,
             quote='Table 1 POWER SUPPLY INTERFACE: "Supply Voltage 3.15 3.3 3.45 V"',
             note='The pin table says "3.3 V +-10%"; Table 1 gives 3.15-3.45 V, the stricter. Abs max 5.5 V. 3.5 mA.'),
        dict(num='6', name='DNC', kind='nc', function='Do not connect'),
        dict(num='7', name='VPOS', kind='power_in', function='Supply (no decoupling needed on pin 7)', vmin=3.15, vmax=3.45,
             quote='Table 1 POWER SUPPLY INTERFACE: "Supply Voltage 3.15 3.3 3.45 V"'),
        dict(num='8', name='DNC', kind='nc', function='Do not connect'),
        dict(num='9', name='CRMS', kind='analog', function='RMS averaging capacitor, between DECL and CRMS'),
        dict(num='10', name='VRMS', kind='output',
             function='RMS output, linear in dB: 36.5 mV/dB, intercept -35.2 dBm (10 MHz); 0.54 V at -20 dBm, 1.63 V at +10 dBm'),
        dict(num='11', name='GND', kind='ground', function='Device ground'),
        dict(num='12', name='Q', kind='output', function='Threshold flip-flop output, latches high above the VIN- threshold'),
        dict(num='13', name='Q_N', kind='output', function='Threshold flip-flop output, complement (Q-bar in the figure)'),
        dict(num='14', name='ENBL', kind='input', function='Enable: 2 V to VPOS on, 0-0.6 V off (100 uA)',
             note='Table 1: "Voltage Level to Enable 2 VPOS V": not above VPOS. Tie to VPOS.'),
        dict(num='15', name='RST', kind='input', function='Flip-flop reset, high clears Q (unused: to ground)'),
        dict(num='16', name='VIN-', kind='input', function='Comparator threshold; at VPOS the comparator is disabled'),
        dict(num='EP', name='EPAD', kind='ground', function='Exposed pad: to the ground plane'),
    ],
    notes=['Input range (+-1 dB, 3-point cal) -30 to +15 dBm at 10 MHz; slope 36.5 mV/dB (-25 to -10 dBm), 35.3 mV/dB '
           '(-10 to +10 dBm); intercept -35.2 dBm.  VRMS at -30 dBm is about 0.19 V, at +15 dBm about 1.8 V.',
           'Drift (-40 to +85 C) at 10 MHz: -0.1/+0.2 dB at +10 dBm, -0.2/+0.2 dB at -15 dBm.',
           'Abs max RF input 25 dBm (with the 82.5 ohm shunt).  Comparator and latch are unused here: VIN- to VPOS, RST low.',
           'Not stocked at JLCPCB in quantity (C206813, 2): consigned.'],
)

PINS['LTC6957_1'] = dict(
    part='LTC6957IMS-1#TRPBF (LTC6957IMS-1)',
    lcsc='C689884',
    package='MSOP-12 (ADI/LTC MS12), 0.65 mm pitch, no exposed pad',
    source=("datasheets/6957fb.pdf Rev B (txt datasheets/txt/ltc6957_6957fb.txt): pin figure p.2 (the -1 and -2 share it), "
            "PIN FUNCTIONS p.16 (lines 1192-1219), ELECTRICAL CHARACTERISTICS LTC6957-1 (lines 164-218), 'LVPECL Outputs of "
            "the LTC6957-1' and Figure 9 (lines 1838-1876)"),
    pins=[dict(p, kind=p['kind']) for p in PINS['LTC6957_2']['pins'] if p['num'] not in ('2', '8', '9', '10', '11')] + [
        dict(num='2', name='V+', kind='power_in', vmin=3.15, vmax=3.45,
             quote='ELECTRICAL CHARACTERISTICS LTC6957-1: "V+ V+ Operating Supply Voltage Range RLOAD = 50Ω to (V+– 2V) 3.15 3.3 3.45 V"',
             function='Supply; 0.1 uF to GND (pin 5)', note='Abs max 3.6 V. 15 mA one output enabled, no loads, plus the terminations.'),
        dict(num='8', name='OUT2+', kind='output', function='LVPECL output 2, positive (unused: SD2 high, left open)'),
        dict(num='9', name='OUT2-', kind='output', function='LVPECL output 2, negative (unused)'),
        dict(num='10', name='OUT1-', kind='output', function='LVPECL output 1, negative: needs an external pull-down'),
        dict(num='11', name='OUT1+', kind='output', function='LVPECL output 1, positive: needs an external pull-down'),
    ],
    notes=['"As with most ECL outputs, there are no internal pull-down devices so the user must provide both termination '
           'and biasing external to the device" (line 1841).  Disabled outputs are pulled high.',
           'Into the LMX2572 (AC-coupled, OSCin 0.15-1 V per leg, differential): 150 ohm from each of OUT1+ and OUT1- to '
           'GND at the LTC6957, a series 100 nF in each leg, 100 ohm across OSCinP/OSCinM at the PLL (IPBUF_TYPE 0, '
           'IPBUF_TERM 0).  About 12.7 mA a leg at the 1.9 V common mode; each leg swings about 0.8 V p-p (VOD +-660 to '
           '+-965 mV), inside the 1 V limit.',
           'Delay drift 0.10-0.15 ps/C (the -2: 0.5-1.8); 4 ps/V typ, 50 max.  Discontinued family: JLCPCB\'s stock is the last.'],
)

# The two-port filters: one symbol (Filter2), footprints numbered IN 1, OUT 2, GND 3.
def _filter2(part, lcsc, package, source, ds_in, ds_out, ds_gnd, notes):
    return dict(part=part, lcsc=lcsc, package=package, source=source, notes=notes,
                pins=[dict(num='1', name='IN', kind='passive', function='RF input (the filter is bidirectional)', ds_pins=ds_in),
                      dict(num='2', name='OUT', kind='passive', function='RF output', ds_pins=ds_out),
                      dict(num='3', name='GND', kind='ground', function='Every ground pad', ds_pins=ds_gnd)])


for _n, _c, _f in (('LFCG-360+', 'C29788849', 'DC-360 MHz, 3 dB at 500 MHz, 3 W'), ('LFCG-1200+', 'C2683448', 'DC-1200 MHz, 3 dB at 1470 MHz'),
                   ('LFCG-1800+', 'C4989717', 'DC-1800 MHz, 3 dB at 2030 MHz')):
    PINS[_n] = _filter2(_n, _c, 'Mini-Circuits GE0805C-2: 2.00 x 1.25 x 0.95 mm, 8 pads; suggested layout PL-429',
                        'datasheets/revb/%s.pdf, "Pad Description" / "Pad Connections" and PL-429 (page 4 for LFCG-360+)' % _n,
                        ['8'], ['4'], ['1', '2', '3', '5', '6', '7'],
                        ['LTCC low-pass, %s.  RF1 (pad 8) input, RF2 (pad 4) output; "bi-directional, RF1 and RF2 ports may be '
                         'interchanged".  DC blocks required if DC is present.' % _f])

PINS['N016MD9S'] = _filter2(
    'N016MD9S', None, 'Knowles DLI shielded ceramic notch, 6.35 x 6.35 x 2.54 mm max; ground pad under the body, RF pads in '
    'notches at the middle of two opposite edges',
    'datasheets/notch_parts/Knowles_DLI_N016MD9S_notch.pdf (June 2020): Electrical Specifications p.1, Physical Dimensions p.2',
    ['RF (left edge)'], ['RF (right edge)'], ['ground pad'],
    ['Notch 1575 MHz, 20 dB at 1570-1580 MHz; pass bands DC-1300 and 1800-3000 MHz at 1.5 dB, RL 12 dB.  Symmetric: either '
     'RF pad may be the input.  No land pattern is published: "Ensure adequate grounding beneath the part."'])

PINS['N012ME9S'] = _filter2(
    'N012ME9S', None, 'Knowles DLI shielded ceramic notch, 8.89 x 7.62 x 2.62 mm max (0.350 x 0.300 x 0.103 in); RF pads at '
    'the middle of the two 7.62 mm ends',
    'datasheets/notch_parts/Knowles_DLI_N012ME9S_notch.pdf (March 2019)',
    ['RF (left end)'], ['RF (right end)'], ['ground pad'],
    ['Notch 1227 MHz, 20 dB at 1222-1233 MHz only; pass bands 500-1000 and 1500-2000 MHz at 1.5 dB.  NOT FITTED in rev B.'])

PINS['B8666'] = dict(
    part='B39162B8666L210',
    lcsc=None,
    package='RF360 SMD1713-10P: 1.7 x 1.3 x 0.5 mm, 10 pads',
    source=("datasheets/notch_parts/RF360_B39162B8666L210_B8666_extractor.pdf (TDK/EPCOS, 8 Sep 2016): 3 Package, "
            "4 Pin configuration and the land pattern (page 4 of 23)"),
    pins=[
        dict(num='1', name='ANT', kind='passive', function='Antenna port, 50 ohm (the input here)', ds_pins=['1']),
        dict(num='9', name='CELL', kind='passive', function='Cellular port, 50 ohm: the path that passes 699-960 MHz and '
             '1427-2690 MHz (the output here)', ds_pins=['9']),
        dict(num='4', name='GNSS', kind='passive', function='BeiDou/GPS/Glonass port, 50 ohm: terminate in 50 ohm',
             ds_pins=['4']),
        dict(num='2', name='GND', kind='ground', function='Every ground pad', ds_pins=['2', '3', '5', '6', '7', '8', '10']),
    ],
    notes=['ANT (pad 1) and CELL (pad 9) share one edge, 0.65 mm apart; GNSS (pad 4) is the far corner of the ANT row.',
           'RF360\'s land pattern leaves 0.0625 mm between the middle ground bars (10, 5) and pads 1, 9, 4: under JLCPCB\'s '
           'minimum.  gen/footprints.py trims the rows to 0.25 mm tall at the same outer edge and the bars to 0.22 mm: '
           '0.1025 mm.',
           'Not stocked at JLCPCB (C3283682, 0): consigned (Mouser).'],
)

PINS['SAFFB1G56AC0F0A'] = dict(
    part='SAFFB1G56AC0F0AR1X',
    lcsc='C910729',
    package='Murata 1109 (1.1 x 0.9 x 0.5 mm max), 5 pads',
    source=("datasheets/revb/murata_SAFFB1G56AC0F0A.pdf, Rev. L, 'Package Dimensions & Recommended Land Pattern' (page 2 of 7). "
            "NB the copy in datasheets/gnss_timing/ named murata_SAFFB1G56AC0F0A.pdf holds the SAFFW1G56AA0E0A and vice versa"),
    pins=[
        dict(num='1', name='IN', kind='passive', function='Unbalanced port (the input here)'),
        dict(num='4', name='OUT', kind='passive', function='Unbalanced port (the output here)'),
        dict(num='2', name='GND', kind='ground', function='Ground'),
        dict(num='3', name='GND', kind='ground', function='Ground'),
        dict(num='5', name='GND', kind='ground', function='Ground'),
    ],
    notes=['L1 group: 1.1 dB typ at 1574-1576 MHz, 1.6 dB at 1559-1563 and 1597.6-1605.9 MHz; 45-49 dB at 10-960 and '
           '1427-1463 MHz (all minimum -30 to +85 C).  3 V dc maximum between terminals.'],
)

PINS['BGA524N6'] = dict(
    part='BGA524N6E6329XTSA1 (JLCPCB C6752883)',
    lcsc='C6752883',
    package='TSNP-6-2 / TSNP-6-10, 0.7 x 1.1 x 0.375 mm, 0.4 mm pitch',
    source=("datasheets/revb/bga524n6.pdf, Infineon Data Sheet Rev. 3.5 2021-08-31 (txt datasheets/txt/bga524n6.txt): Table 1 "
            "pin definition (lines 210-219), Table 5 at VCC = 2.8 V (lines 337-370), Figure 2 / Table 6 application (lines "
            "395-424), Figure 7 footprint (page 15)"),
    pins=[
        dict(num='1', name='GND', kind='ground', function='Ground'),
        dict(num='2', name='VCC', kind='power_in', function='DC supply', vmin=1.5, vmax=3.3,
             quote='Table 5: "Supply voltage VCC 1.5 – 3.3 V"', note='Abs max 3.6 V; 2.6 mA typ at 2.8 V.'),
        dict(num='3', name='AO', kind='output', function='LNA output, matched to 50 ohm internally'),
        dict(num='4', name='GND', kind='ground', function='Ground (GNDRF in Figure 2)'),
        dict(num='5', name='AI', kind='input', function='LNA input: 8.2 nH series (Murata LQW, 0402) matches it',
             note='Abs max VAI 0.9 V: DC block it (C1, 1 nF, or a SAW in front).'),
        dict(num='6', name='PON', kind='input', function='Power on: 1.0 V to VCC on, 0-0.4 V off; 5 us settling',
             note=('Abs max VPON -0.3 to VCC + 0.3 V, VCC included when it is off.  A 3.3 V control on a 2.8 V LNA is over: '
                   'tie PON to the LNA\'s own VCC and switch the LP5907\'s EN, or buffer it on the LNA rail.')),
    ],
    notes=['19.6 dB, 0.55 dB NF at 1550-1615 MHz; IP1dB -12 dBm; stable to 10 GHz (k > 2).  One external part: L1 8.2 nH.',
           'Two ordering codes in the field: E6327 (TSNP-6-2) and E6329; Figure 7 gives one footprint for both packages.'],
)

PINS['LP5907'] = dict(
    part='LP5907MFX-2.8/NOPB',
    lcsc='C186700',
    package='SOT-23-5 (TI DBV)',
    source=("datasheets/lp5907.pdf, TI SNVS798 (txt datasheets/txt/lp5907.txt): Figure 4-3 DBV and Table 4-2 Pin Functions "
            "(lines 132-155), Recommended Operating Conditions (lines 199-200)"),
    pins=[
        dict(num='1', name='IN', kind='power_in', function='Input supply; 1 uF', vmin=2.2, vmax=5.5,
             quote='Recommended Operating Conditions: "VIN Input supply voltage 2.2 5.5 V"'),
        dict(num='2', name='GND', kind='ground', function='Ground'),
        dict(num='3', name='EN', kind='input', function='Enable, high on; internal 1 Mohm pull-down',
             note='Recommended Operating Conditions: "VEN Enable input voltage 0 5.5 V": any level up to 5.5 V, VIN off or on.'),
        dict(num='4', name='NC', kind='nc', function='No internal connection'),
        dict(num='5', name='OUT', kind='power_out', function='2.8 V regulated output, 250 mA; 1 uF; 230 ohm discharge when off'),
    ],
    notes=['Output tolerance +-2 % over line, load and temperature: +2V8_GNSS is 2.744-2.856 V.'],
)

PINS['HD3SS3212'] = dict(
    part='HD3SS3212IRKSR',
    lcsc='C544517',
    package='VQFN-20 (TI RKS0020A), 2.5 x 4.5 mm, 0.5 mm pitch, thermal pad 1 x 3 mm',
    source=("datasheets/revb/hd3ss3212.pdf, TI SLASE74F (txt datasheets/txt/hd3ss3212.txt): 'RKS Package' figure and Pin "
            "Functions (lines 196-270), Recommended Operating Conditions (lines 294-300), RKS0020A outline and land pattern "
            "(pages 20-22)"),
    pins=[
        dict(num='1', name='RSVD1', kind='passive', function='Reserved: leave open or tie to VCC'),
        dict(num='2', name='OEn', kind='input', function='Chip enable, active low: L normal, H shutdown', vmin=-0.1, vmax=3.6,
             quote='Recommended Operating Conditions: "Vil Input low voltage (SEL, OEn pins) –0.1 0.8 V"'),
        dict(num='3', name='A0p', kind='bidir', function='Port A (common), channel 0, positive'),
        dict(num='4', name='A0n', kind='bidir', function='Port A (common), channel 0, negative'),
        dict(num='5', name='GND', kind='ground', function='Ground'),
        dict(num='6', name='VCC', kind='power_in', function='3.3 V supply', vmin=2.7, vmax=3.6,
             quote='Recommended Operating Conditions: "VCC Supply voltage 2.7 3.6 V"'),
        dict(num='7', name='A1p', kind='bidir', function='Port A (common), channel 1, positive'),
        dict(num='8', name='A1n', kind='bidir', function='Port A (common), channel 1, negative'),
        dict(num='9', name='SEL', kind='input', function='Port select: L A to B, H A to C', vmin=-0.1, vmax=3.6,
             quote='Recommended Operating Conditions: "Vih Input high voltage (SEL, OEn pins) 1.7 VCC V"'),
        dict(num='10', name='RSVD2', kind='passive', function='Reserved: leave open or tie to VCC'),
        dict(num='11', name='GND', kind='ground', function='Ground'),
        dict(num='12', name='C1n', kind='bidir', function='Port C, channel 1, negative'),
        dict(num='13', name='C1p', kind='bidir', function='Port C, channel 1, positive'),
        dict(num='14', name='C0n', kind='bidir', function='Port C, channel 0, negative'),
        dict(num='15', name='C0p', kind='bidir', function='Port C, channel 0, positive'),
        dict(num='16', name='B1n', kind='bidir', function='Port B, channel 1, negative'),
        dict(num='17', name='B1p', kind='bidir', function='Port B, channel 1, positive'),
        dict(num='18', name='B0n', kind='bidir', function='Port B, channel 0, negative'),
        dict(num='19', name='B0p', kind='bidir', function='Port B, channel 0, positive'),
        dict(num='20', name='GND', kind='ground', function='Ground'),
        dict(num='EP', name='GND', kind='ground', function='Thermal pad: "must be soldered to the printed circuit board"'),
    ],
    notes=['Port A is the common side; SEL low connects A to B, SEL high A to C.  An unselected port has a 20 kohm pull-down.',
           'High-speed pins: -0.5 to 2.5 V abs max, 0-1.8 Vpp differential: AC-couple on both sides.',
           '-3 dB bandwidth 8 GHz; 0.8 dB at 2.5 GHz.  -40 to +85 C (the I grade; C544517 is HD3SS3212IRKSR).'],
)


# run last, after every table above (a block mid-file printed and checked only the tables before it)
# DroneChirp-ECP5's own parts (gen/pintables_board.py): the ECP5, the delay chip, the memories, the PHY, the FTDI...
import pintables_board as _PB
_PB.merge(PINS)


if __name__ == "__main__":
    for key, part in PINS.items():
        print("%-22s %3d pins  %s" % (key, len(part["pins"]), part["package"][:70]))
    problems = check()
    print("\n".join(problems) if problems else "schema check: OK")
