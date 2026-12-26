# Pin audit config: ~/pcbs/DroneChirp-ECP5, rev A (phase 1: the schematic).  CLAUDE_PCB.md's top block, gates 2a-2c:
#
#   python3 tools/pin_audit.py tools/pin_audit_config.py -v > build/pin_audit.out
#
# PARTS: the pod's hand-checked tables (tools/pin_audit_config_pod.py, DroneChirp-TXR's, every range quoted from its data
# sheet) for the parts that carried over, and for this board's own parts tables generated from gen/pintables_board.py
# (whose every supply pin carries vmin, vmax and the data sheet's line quoted: one source, the same that draws the
# symbols).  RAILS: this board's rails, each range derived below from its regulator.  PAIRS: every pair from the
# connector or chip that drives it to the pin that receives it, by pin function.
import contextlib, io, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "gen"))
NETLIST = '../hardware/checks/netlist.net'

with contextlib.redirect_stdout(io.StringIO()):          # its derived pod rails are re-derived here
    import pin_audit_config_pod as POD
import pintables as PT
import parts as PARTS_TABLE

CITES = POD.CITES
Q, gnd = POD.Q, POD.gnd

# ---- parts --------------------------------------------------------------------------------------------------------
PARTS = {k: v for k, v in POD.PARTS.items() if not k.startswith('SYZYGY')}
# the pod's tables are keyed by value; a part whose value changed here is re-keyed
_SUPPLY = re.compile(r'^(~?\{?)?(V(CC|DD|EE|SS|IO|CORE|PHY|PLL|REG|REF|IN|BAT|BUS|USB|AUX|A|D|S|\+|-)\w*|AVDD\w*|DVDD\w*|'
                     r'A?GND\w*|EP|PAD|REG_?OUT\w*)$', re.I)
# pins whose names look like supplies but are not powered (each with its range, the data sheet's words quoted)
EXTRA = {
    ('FT2232HL', '49'): ('VREGOUT', 1.71, 1.89, 'datasheets/txt/DS_FT2232H.txt:3223 "VREGOUT Voltage regulator Output 1.71 1.80 1.89 V"'),
    ('RTL8211F', '30'): ('REG_OUT', 0.95, 1.05, 'datasheets/txt/RTL8211F-CG-Datasheet.txt:2515 "AVDD10, DVDD10 0.95 1.0 1.05 V" (REG_OUT feeds only them, line 2204)'),
    ('LFE5UM5G-45F', 'T13'): ('NC', None, None, 'TN-02038 3.8: "Leave the VCCAUXA, VCCHRX ... open" for an unused channel (DCU1 ch1)'),
    ('LM7480', '3'): ('VSNS', -0.3, 70.0, 'datasheets/txt/lm7480.txt:193 "VSNS, SW, EN/UVLO, C, OV, OUT to GND, V(A) > 0 V -0.3 70 V" (abs max; the ROC has no VSNS row)'),
    ('LM61460', '2'): ('VCC', 0.0, 5.5, 'datasheets/txt/lm61460.txt:224 "VCC to AGND, PGND -0.3 5.5 V" (abs max: the internal LDO\'s output, a capacitor only)'),
    ('LM76005', '8'): ('VCC', 0.0, 5.5, 'datasheets/txt/lm76005.txt:263 "VCC to AGND -0.3 5.5" (abs max: the internal LDO output, a capacitor only)'),
    ('ADS7128', '8'): ('DECAP', 0.0, 2.1, 'datasheets/txt/ads7128.txt:253 "ADDR GND - 0.3 2.1 V" (DECAP, the internal supply output, also drives ADDR here: 0x17)'),
    ('EMMC153', 'C2'): ('VDDI', 0.0, 3.6, 'datasheets/txt/femdrw128g.txt:291 "VDDi is internal power node, not the power supply. Connect 1uF capacitor VDDi to ground." (bounded by VCC, 3.6 V)'),
    ('TPS22918', '6'): ('VOUT', 0.0, 5.5, 'datasheets/txt/tps22918.txt:220 "VOUT Output voltage VIN" (VIN at most 5.5 V, line 218)'),
    ('TPS2121', '1'): ('OUT', 0.0, 22.0, 'datasheets/txt/tps2121.txt:247 "VOUT Output Voltage Range OUT 0 22 V"'),
    ('INA226', '8'): ('VBUS', 0.0, 36.0, 'datasheets/txt/ina226.txt:15 "voltages that can vary from 0V to 36V" (abs max 40 V, line 153)'),
    # netlist rp13 and rp14 (2026-12-01): the two level converters (U412 lane A, U413 lane B, wired alike).  RESET on
    # DVDD; AIN2 the divided rail tap; AIN0 / AIN1 across the flip-flop's thermistor and REFP / REFN across its 200 k
    ('ADS112C04', '1'): ('RESET', 2.36, 3.369, 'datasheets/txt/ads112c04.txt:289 "RESET DGND DVDD" (input voltage, at most DVDD) and '
                         'line 3159 "Tie the RESET pin to DVDD if the RESET pin is not used"; VIH 0.7 DVDD (line 458)'),
    ('ADS112C04', '5'): ('AIN2', 0.0, 2.048, 'datasheets/txt/ads112c04.txt:398 "VREF Reference voltage 2.048 V": full scale at gain 1 '
                         '(the Kelvin tap of +2V5_CML at the lane\'s flip-flop through 16.9 k / 16.9 k: 1.27 V)'),
    ('ADS112C04', '7'): ('REFP', 0.75, 3.324, 'datasheets/txt/ads112c04.txt:279-281 "VREF Differential reference input voltage 0.75 2.5 '
                         'AVDD - AVSS", "V(REFP) V(REFN) + 0.75 AVDD + 0.1" (REFN on ground; the thermistor chain\'s 200 k: 2.18 V at 65 C)'),
    ('ADS112C04', '6'): ('REFN', -0.1, 0.1, 'datasheets/txt/ads112c04.txt:280 "V(REFN) Absolute negative reference voltage AVSS - 0.1 '
                         'V(REFP) - 0.75" (on ground)'),
    ('ADS112C04', '9'): ('AIN0', 0.2, 3.024, 'datasheets/txt/ads112c04.txt:1728 equation 6, "AVSS + 0.2 V <= VAINP, VAINN <= AVDD - 0.2 V" '
                         '(PGA on, gain up to 4; at gain 64 and 28 mV equation 7 gives 0.41-2.81 V, and the pair sits at 2.16-2.26 V from 59 C up)'),
    ('ADS112C04', '8'): ('AIN1', 0.2, 3.024, 'datasheets/txt/ads112c04.txt:1728 equation 6 (the thermistor\'s lower end, with REFP)'),
    ('MAX6369', '5'): ('SET1', 2.693, 3.666, 'datasheets/txt/max6369.txt:120 "Input High Voltage VIH WDI, SET0, SET1, SET2 0.8 x VCC" '
                       '(VCC at most 3.366 V here) and line 75 "SET0, SET1, SET2 -0.3V to (VCC + 0.3V)"'),
}
# board value -> pin table key (gen/pintables_board.py)
VALUE_TABLE = {'LFE5UM5G-45F-8BG381C': 'LFE5UM5G-45F', 'LFE5UM5G-45F-8BG381I': 'LFE5UM5G-45F', 'MC100EP196B': 'MC100EP196B', 'W9825G6KH-6I': 'W9825G6KH',
               'W25Q128JVSIQ': 'W25Q128JVS', 'RTL8211FI-CG': 'RTL8211F', 'FT2232HL': 'FT2232HL', '93LC56B': '93LC56B',
               'USBLC6-2SC6': 'USBLC6-2SC6', 'INA226': 'INA226', '25MHz XO': 'OSC25'}


def _table(key):
    out = {}
    for p in PT.PINS[key]['pins']:
        n, name, kind = p['num'], p['name'], p['kind']
        if (key, n) in EXTRA:
            out[n] = EXTRA[(key, n)]
        elif kind == 'power_in':
            out[n] = (name, p['vmin'], p['vmax'], p['quote'])
        elif kind == 'ground':
            out[n] = (name, 0.0, 0.0, PT.PINS[key]['source'])
        elif kind == 'nc':
            out[n] = ('NC', None, None, PT.PINS[key]['source'])
    return out


for _value, _key in VALUE_TABLE.items():
    PARTS[_value] = _table(_key)
for _value, _key in getattr(PT, 'POWER_TABLES', {}).items():     # the power chain (gen/pintables_board.py POWER_TABLES)
    PARTS[_value] = _table(_key)
# the reference squarer's OUT2 is on here (REF_MON, docs/TELEMETRY.md item 1): SD2 low, as SD1
PARTS['LTC6957-1'] = dict(PARTS['LTC6957-1'])
PARTS['LTC6957-1']['7'] = ('SD2', 0.0, 0.4, POD.Q('ltc6957_6957fb.txt', 228, 'VIL Low Level SD or FILT Input Voltage l 0.4 V') +
                           ' (OUT2 on: REF_MON)')

# the USB-C's VBUS pins are the source, not a load; shield cans and clips have one ground pin and no supply
NOT_IC = {'J1201'} | {r for r in POD._read()[0] if r.startswith('SH')}                                       # the USB-C: its VBUS pins are the source, not a load

# ---- rails ---------------------------------------------------------------------------------------------------------
_COMPS, _NETS, _PINS = POD._read()
RAILS = {
    'GND': (0.0, 0.0),
    # the drone input ahead of the FETs, and the FETs' common drains (the same, less Q1's drop), as built (a reversed
    # battery is the LM74800's fault case, not an operating point)
    'VIN_F': (6.0, 26.0), 'VIN_CD': (5.9, 26.0),
    # the LM61460s' internal LDO outputs (VCC): a capacitor only; its absolute maximum is the range
    'B5_VCC': (0.0, 5.5), 'B3_VCC': (0.0, 5.5), 'H5_VCC': (0.0, 5.5),
    # the drone's input after its protection: 2S empty under load to 6S full (PLAN.md 3.4: 7-26 V; 6.0 V allows 2S sag)
    '+VIN': (6.0, 26.0), '+VIN_BUCK': (6.0, 26.0),
    # USB-C VBUS at the receptacle (USB 2.0: 4.75-5.25 V at the source; 5.5 V the Type-C ceiling); after its 50 mohm
    'VBUS': (4.4, 5.5), 'VBUS_S': (4.4, 5.5),
    # the 5 V buck (its reference +-1 %, the divider's 1 % parts): 4.90-5.10; the mux's on-resistance and the 20 mohm
    # (the LM76005: VFB 0.987-1.017 V, 100 k / 24.9 k at 1 %: 4.87-5.18 V)
    '+5V_BUCK': (4.87, 5.18), 'ISNS_5V_BUCK': (4.87, 5.18), '+5V_HEAT_BUCK': (4.87, 5.18),
    'ISNS_5V': (4.15, 5.5), '+5V': (4.10, 5.5),
    # the heaters' mux (USB: VBUS 4.4 V less 50 + 85 + 20 mohm at 1.6 A)
    'ISNS_HEAT': (4.15, 5.5), '+5V_HEAT': (4.10, 5.5),
    # the 3.3 V buck, its feedback after the 10 mohm shunt: +-2 %
    'ISNS_3V3': (3.234, 3.40), '+3V3': (3.234, 3.366),
    '+3V3_ETH': (3.20, 3.366), '+3V3_FTPHY': (3.20, 3.366), '+1V8_FTDI': (1.71, 1.89), '+1V0_PHY': (0.95, 1.05),
    # the core buck (TLV62569, 0.6 V +-1 % reference, 1 % divider), its feedback after the shunt: 1.176-1.224
    'ISNS_1V2': (1.176, 1.24), '+1V2': (1.176, 1.224),
    # VCCA: TPS7A9401, VOUT = 150 uA x 8.06 k (0.1 % thin film), INR/SS +-1 %, VOS +-2 mV: 1.195-1.223 at its SNS, which
    # (the power helper of layout agent 3, 2026-11-26: the approved SNS move) is now ISNS_VCCA, before the 50 mohm shunt:
    # +1V2_VCCA is 15.5 mV lower at 0.31 A (was SNS after the shunt: ISNS_VCCA 1.195-1.245, +1V2_VCCA 1.195-1.223).
    # VCCHTX and VCCHRX: the same through a bead at <= 52 mA and 2 mA: 30 mV at most
    'ISNS_VCCA': (1.195, 1.223), '+1V2_VCCA': (1.179, 1.223), '+1V2_HTX': (1.149, 1.223), '+1V2_HRX': (1.174, 1.223),
    # +2V5: the LDO's +-1.5 %; VCCAUX and VCCAUXA through beads at <= 0.15 A
    'ISNS_2V5': (2.46, 2.54), '+2V5': (2.45, 2.54), '+2V5_AUX': (2.42, 2.54), '+2V5_AUXA': (2.43, 2.54),
    # the pod's regulators (DroneChirp-TXR's derivation, tools/pin_audit_config_pod.py): +5V is lower here (4.30 V)
    'ISNS_PLL': (3.232, 3.369), 'ISNS_RF': (3.232, 3.369), 'ISNS_CML': (2.482, 2.588), 'ISNS_DLY': (3.232, 3.369),
    '+3V3_PLL': (3.222, 3.369), '+3V3_RF': (3.224, 3.369), '+2V5_CML': (2.472, 2.588), '+3V3_DLY': (3.222, 3.369),
    # the samplers' rail (telemetry sheet): +2V5_CML's regulator and setting, 50 mohm at about 0.5 A
    'ISNS_SMP': (2.482, 2.588), '+2V5_SMP': (2.457, 2.588),
    '+2V8_GNSS': (2.744, 2.856),
    # netlist rp14: each transmit flip-flop's thermistor chain, +3V3_RF - 100 k (1 %) - NTC 10 k - 200 k (0.1 %) - GND.
    # The NTC is 1.45 k at 85 C, 2.56 k at 65 C, 10 k at 25 C and about 236 k at -40 C (B 3380-3434 K).  Its lower end
    # (REFP, AIN1) is +3V3_RF x 200 / (300 + R): 3.369 x 200.2 / 300.65 = 2.24 V hot, 3.224 x 199.8 / 536.8 = 1.20 V at
    # -40 C.  Its upper end (AIN0) adds I x R: 2.26 V hot, 2.62 V at -40 C; never below 2.16 V
    'FF_NTC_A_N': (1.20, 2.25), 'FF_NTC_B_N': (1.20, 2.25), 'FF_NTC_A_P': (2.16, 2.63), 'FF_NTC_B_P': (2.16, 2.63),
    'SNS_SCL': (0.0, 3.366), 'SNS_SDA': (0.0, 3.366),
    # the ADS7128's DECAP (internal supply, about 1.8 V; it also drives ADDR); the second fan-out's VREF, as the first's
    'ADC_DECAP': (0.0, 2.1), 'CC_ADC_DECAP': (0.0, 2.1), 'FO2_VREF': (1.741, 1.794),
    # the microSD's switched supply: +3V3 through the TPS22918 (53 mohm), or 0 V while off
    'SD_VDD': (0.0, 3.366),
    # the eMMC's internal regulator's node (its 1 uF only)
    'EMMC_VDDI': (0.0, 3.6),
    # the FPGA's logic outputs (LVCMOS33 at +3V3), where a divider hangs off one
    # (rp13: RX_SEL also drives SEL of the tap switches U712 and U812, which are now on +3V3_RF, 3.224-3.369 V.  At the
    # tolerance corner RX_SEL high, 3.366 V, stands 0.142 V above that VCC: above the part's recommended VIH maximum,
    # "Vih ... 1.7 VCC" (hd3ss3212.txt:298), inside its absolute maximum, "Control pins -0.5 VCC + 0.5" (line 278).
    # Both rails come from +5V and the FPGA drives RX_SEL only after it has configured.  Accepted by the coordinator,
    # 2026-12-01)
    'GNSS_EN': (0.0, 3.366), 'RX_SEL': (0.0, 3.366), 'TX_EN': (0.0, 3.366),
    # the DNP PGA-103+ options, biased from +3V3_RF through their DNP chokes when fitted
    'Net-(U205-RFOUT)': (3.224, 3.369), 'Net-(U305-RFOUT)': (3.224, 3.369),
}


def _net_of(ref, pin):
    for (r, p), (n, f, t) in _PINS.items():
        if r == ref and p == pin:
            return n
    return None


# sheet-local nets carry their sheet's path in the netlist: add each rail name under every path it appears with
for _name, _rng in list(RAILS.items()):
    for _n, _nodes in _NETS:
        if _n.endswith('/' + _name) and _n not in RAILS:
            RAILS[_n] = _rng

# bias nodes (each a divider or a part's own reference; checked against the netlist's members)
_bias = {
    'P2C_BIAS': (1.031, 1.171),          # +3V3 x 10 k / 30 k, 1 % parts
    'REFMON_BIAS': (1.031, 1.171),       # the same divider for REF_MON (telemetry sheet)
    'DLY_VBB': (1.775 + 0.07, 1.975 + 0.17),  # VCC - 1.425 V (Table 9, at VCC 3.3 V; tracks VCC 1:1): +3V3_DLY 3.222-3.369
    'DLY_FTUNE_A': (1.58, 1.72),         # +3V3_DLY / 2
    'Net-(U104-VAC_REF0)': (0.9, 1.375),
}
for _n, _nodes in _NETS:
    for _b, _rng in _bias.items():
        if _n == _b or _n.endswith('/' + _b):
            RAILS[_n] = _rng

# the samplers' outputs are pulled-up nodes (rails for the power check) that their lines to the receivers pass through
# (the two GNSS samplers' added by Schematic agent 4, 2026-12-01, for the polarity walk through the RX muxes' C ports)
WALK_NETS = {_n for _n, _nodes in _NETS if _n.endswith(('/SM_Q', '/SM_QB', '/G0_Q', '/G0_QB', '/G1_Q', '/G1_QB'))}

# every capacitor between two signal nets sits in a line (AC coupling): walked through
SERIES_C = set()
for _ref, _c in _COMPS.items():
    if _ref.startswith('C'):
        _ns = {_net_of(_ref, '1'), _net_of(_ref, '2')}
        if not any(n in RAILS or (n or '').endswith(('GND', 'GND}')) or (n or '').split('/')[-1].startswith('+') for n in _ns):
            SERIES_C.add(_ref)

# the pod's derived nodes that still hold here (its LMX2572 bypass pins, the ADCLK944's VREF, the flip-flops' VT)
for _n, _rng in POD.RAILS.items():
    if _n.startswith('Net-(U10') or _n.startswith('Net-(U201') or _n.startswith('Net-(U301'):
        RAILS.setdefault(_n, _rng)


def _ohms(v):
    m = re.match(r'^([\d.]+)\s*([kKmM]?)', v or '')
    if not m:
        return None
    return float(m.group(1)) * {'': 1.0, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'm': 1e6}[m.group(2)]


def _rail_of(net):
    if net in RAILS:
        return RAILS[net]
    return None


def derive(net, tol=0.01):
    """A node held by resistors to known rails (capacitors and IC pins draw no DC): its range, each resistor +-tol,
    each rail at its ends.  None when any resistor's far end is not a known rail."""
    terms = []
    for (ref, pin), (n, f, t) in _PINS.items():
        if n != net or not ref.startswith('R'):
            continue
        if _COMPS[ref]['dnp']:
            continue
        other = _net_of(ref, '2' if pin == '1' else '1')
        r, rng = _ohms(_COMPS[ref]['value']), _rail_of(other)
        if r is None or rng is None:
            return None
        terms.append((r, rng))
    if not terms:
        return None
    import itertools
    vals = []
    for signs in itertools.product((-1, 1), repeat=len(terms)):
        for ends in itertools.product((0, 1), repeat=len(terms)):
            g = sum(1 / (r * (1 + sg * tol)) for (r, _), sg in zip(terms, signs))
            i = sum(rng[e] / (r * (1 + sg * tol)) for (r, rng), sg, e in zip(terms, signs, ends))
            vals.append(i / g)
    return (round(min(vals), 3), round(max(vals), 3))


# TPS7A9401 NR/SS: 150 uA x the resistor to ground, +-1 % (its data sheet, tps7a94.txt:280-282) and the resistor's tolerance
for _n, _nodes in _NETS:
    if re.search(r'-NR\{slash\}SS\)$', _n) or _n.endswith('_NR'):
        rs = [r for r, p, f, t in _nodes if r.startswith('R')]
        if len(rs) == 1:
            v = 150e-6 * _ohms(_COMPS[rs[0]]['value'])
            RAILS.setdefault(_n, (round(v * 0.98, 3), round(v * 1.02, 3)))
# every other node a resistive divider between known rails sets, where a table asks for its voltage (two passes: a
# divider may hang off a derived node)
NEED = set()
for (_r, _p), (_n, _f, _t) in _PINS.items():
    _tab = PARTS.get(_COMPS.get(_r, {}).get('value'))
    if _tab and _p in _tab and _tab[_p][1] is not None:
        NEED.add(_n)
for _pass in range(2):
    for _n, _nodes in _NETS:
        if _n in RAILS or _n not in NEED:
            continue
        rng = derive(_n)
        if rng:
            RAILS[_n] = rng

DNP = {}
# netlist rp13: the two links that carry the reference round the LTC6957-1 are fitted together (with U101 left off).
# A variant can only add parts, so this checks them fitted with U101 still on, the mistake: IN+ on OUT1+ and IN- on
# OUT1- latch the squarer, and no pin is tied to a rail (the - leg ends on IN-'s 100 nF, not on ground)
# (rp17) the links are fitted and U101 is not: refitting U101 alone is the variant the DNP loop checks by itself
VARIANTS = {}
PASSTHRU = {'USBLC6-2SC6': {'1': '6', '6': '1', '3': '4', '4': '3'}, '100': {'1': '1', '2': '2'}}
F, FF_A, FF_B, MUX0, MUX1, LMK, PLL, DLY = 'U1001', 'U201', 'U301', 'U711', 'U811', 'U104', 'U102', 'U105'
PAIRS = [
    # USB: the receptacle's D+ (A6, B6) through the USBLC6's I/O1 (1 -> 6; rp8, the swap helper: I/O2 before) to the
    # FT2232H's DP (pin 8): REVB 13's fault
    ('USB D+ J1201.A6 -> U1202 DP', ('J1201', 'A6'), ('U1202', r'^DP_'), ('U1202', r'^DM_')),
    ('USB D- J1201.A7 -> U1202 DM', ('J1201', 'A7'), ('U1202', r'^DM_'), ('U1202', r'^DP_')),
    # the lanes out: the FPGA's HDTX to the flip-flops' D (100 nF at the flip-flop)
    # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check) P/N swapped at the blocks' entries, so the pair
    # runs straight from the balls: TXn_P into D-bar; the gateware inverts DCU0 CH0/CH1's TX polarity
    ('TX0_P W4 -> U201 D_N (swapped; gateware inverts)', (F, 'W4'), (FF_A, r'^D_N_'), (FF_A, r'^D_\d+$')),
    ('TX0_N W5 -> U201 D (swapped)', (F, 'W5'), (FF_A, r'^D_\d+$'), (FF_A, r'^D_N_')),
    ('TX1_P W8 -> U301 D_N (swapped; gateware inverts)', (F, 'W8'), (FF_B, r'^D_N_'), (FF_B, r'^D_\d+$')),
    ('TX1_N W9 -> U301 D (swapped)', (F, 'W9'), (FF_B, r'^D_\d+$'), (FF_B, r'^D_N_')),
    # the receivers: the RX muxes' common port (100 nF) to the FPGA's HDRX
    # (rp8) the muxes wired with the channel's p and n legs swapped on A, B and C (as U?12): no polarity change
    ('RX0_P Y5 <- U711 A0n (p/n-swapped mux)', (F, 'Y5'), (MUX0, r'^A0n'), (MUX0, r'^A0p')),
    ('RX0_N Y6 <- U711 A0p (p/n-swapped mux)', (F, 'Y6'), (MUX0, r'^A0p'), (MUX0, r'^A0n')),
    ('RX1_P Y7 <- U811 A0n (p/n-swapped mux)', (F, 'Y7'), (MUX1, r'^A0n'), (MUX1, r'^A0p')),
    ('RX1_N Y8 <- U811 A0p (p/n-swapped mux)', (F, 'Y8'), (MUX1, r'^A0p'), (MUX1, r'^A0n')),
    # references: LMK1D1204 OUT0 to DCU0's REFCLK, OUT3 to DCU1's, OUT1 to the PCLK pair
    ('REFCLK_P Y11 <- U104 OUT0_P', (F, 'Y11'), (LMK, r'^OUT0_P'), (LMK, r'^OUT0_N')),
    ('REFCLK_N Y12 <- U104 OUT0_N', (F, 'Y12'), (LMK, r'^OUT0_N'), (LMK, r'^OUT0_P')),
    ('REFCLK1_P Y19 <- U104 OUT3_P', (F, 'Y19'), (LMK, r'^OUT3_P'), (LMK, r'^OUT3_N')),
    ('REFCLK1_N W20 <- U104 OUT3_N', (F, 'W20'), (LMK, r'^OUT3_N'), (LMK, r'^OUT3_P')),
    ('P2C_CLK_P G2 <- U104 OUT1_P', (F, 'G2'), (LMK, r'^OUT1_P'), (LMK, r'^OUT1_N')),
    ('P2C_CLK_N F1 <- U104 OUT1_N', (F, 'F1'), (LMK, r'^OUT1_N'), (LMK, r'^OUT1_P')),
    # the delay chip: RFoutB in, its Q out to the LMK1D1204's IN0
    # (rp8) both pairs swapped (U105 on the bottom): the two inversions cancel
    ('U102 RFoutBP -> U105 IN_N (swapped)', (PLL, '19'), (DLY, r'^IN_N_'), (DLY, r'^IN_4')),
    ('U102 RFoutBM -> U105 IN (swapped)', (PLL, '18'), (DLY, r'^IN_4'), (DLY, r'^IN_N_')),
    ('U105 Q_N -> U104 IN0_P (swapped)', (DLY, '20'), (LMK, r'^IN0_P'), (LMK, r'^IN0_N')),
    ('U105 Q -> U104 IN0_N (swapped)', (DLY, '21'), (LMK, r'^IN0_N'), (LMK, r'^IN0_P')),
    # the DCU1 test port
    ('TX2_P W13 -> J1003', (F, 'W13'), ('J1003', r'^In'), ('J1004', r'^In')),
    ('TX2_N W14 -> J1004', (F, 'W14'), ('J1004', r'^In'), ('J1003', r'^In')),
    # the fifth sampler (telemetry sheet) into DCU1 ch0's receiver
    # (rp8) swapped at the blocks' exits: the gateware negates the monitor's sampled bits
    ('RX2_P Y14 <- U1403 Q_N (swapped; gateware negates)', (F, 'Y14'), ('U1403', r'^Q_N_'), ('U1403', r'^Q_11')),
    ('RX2_N Y15 <- U1403 Q (swapped)', (F, 'Y15'), ('U1403', r'^Q_11'), ('U1403', r'^Q_N_')),
    # REF_MON: the LTC6957-1's OUT2 into its PCLK pair (100 nF a leg; bank 3's L20/M20 since 2026-11-26)
    # (rp8) swapped at the blocks' exits: an edge counter, the inversion does not matter
    ('REF_MON_P L20 <- U101 OUT2- (swapped)', (F, 'L20'), ('U101', r'^OUT2-'), ('U101', r'^OUT2\+')),
    ('REF_MON_N M20 <- U101 OUT2+ (swapped)', (F, 'M20'), ('U101', r'^OUT2\+'), ('U101', r'^OUT2-')),
    # the 5 GHz clock: the first fan-out's Q1 to the second's input, the second's outputs to the three samplers
    ('U103 Q1 -> U1401 CLK', ('U103', '12'), ('U1401', r'^CLK_1'), ('U1401', r'^CLK_N')),
    ('U103 Q1_N -> U1401 CLK_N', ('U103', '11'), ('U1401', r'^CLK_N'), ('U1401', r'^CLK_1')),
    ('U1401 Q0 -> U710 CLK', ('U1401', '15'), ('U710', r'^CLK_6'), ('U710', r'^CLK_N')),
    ('U1401 Q0_N -> U710 CLK_N', ('U1401', '14'), ('U710', r'^CLK_N'), ('U710', r'^CLK_6')),
    ('U1401 Q1 -> U810 CLK', ('U1401', '12'), ('U810', r'^CLK_6'), ('U810', r'^CLK_N')),
    ('U1401 Q1_N -> U810 CLK_N', ('U1401', '11'), ('U810', r'^CLK_N'), ('U810', r'^CLK_6')),
    # (rp8) CLK_SM swapped at the blocks' entries: the monitor samples on the other edge, a static 100 ps
    ('U1401 Q2 -> U1403 CLK_N (swapped)', ('U1401', '10'), ('U1403', r'^CLK_N'), ('U1403', r'^CLK_6')),
    ('U1401 Q2_N -> U1403 CLK (swapped)', ('U1401', '9'), ('U1403', r'^CLK_6'), ('U1403', r'^CLK_N')),
    # Ethernet: the PHY's MDI pairs to the jack's
    *[('MDI%d%s U1101 -> J1101' % (k, s), ('U1101', pin), ('J1101', r'^MDI%d\%s_' % (k, '+' if s == 'P' else '-')),
       ('J1101', r'^MDI%d\%s_' % (k, '-' if s == 'P' else '+')))
      for k, (pp, pn) in enumerate((('1', '2'), ('4', '5'), ('6', '7'), ('9', '10'))) for s, pin in (('P', pp), ('N', pn))],
    # the pod's own: the reference into the PLL, the bit clock to both flip-flops (DroneChirp-TXR's)
    ('U101 OUT1+ -> U102 OSCinP', ('U101', '11'), (PLL, r'^OSCinP'), (PLL, r'^OSCinM')),
    ('U101 OUT1- -> U102 OSCinM', ('U101', '10'), (PLL, r'^OSCinM'), (PLL, r'^OSCinP')),
    ('U102 RFoutAP -> U103 CLK', (PLL, '23'), ('U103', r'^CLK_\d+$'), ('U103', r'^CLK_N_')),
    ('U102 RFoutAM -> U103 CLK_N', (PLL, '22'), ('U103', r'^CLK_N_'), ('U103', r'^CLK_\d+$')),
    ('U103 Q0 -> U201 CLK', ('U103', '15'), (FF_A, r'^CLK_\d+$'), (FF_A, r'^CLK_N_')),
    ('U103 Q0_N -> U201 CLK_N', ('U103', '14'), (FF_A, r'^CLK_N_'), (FF_A, r'^CLK_\d+$')),
    ('U103 Q2 -> U301 CLK', ('U103', '10'), (FF_B, r'^CLK_\d+$'), (FF_B, r'^CLK_N_')),
    ('U103 Q2_N -> U301 CLK_N', ('U103', '9'), (FF_B, r'^CLK_N_'), (FF_B, r'^CLK_\d+$')),
    # ---- every other complementary pin pair (Schematic agent 4, 2026-12-01: the rules auditor's 18 unwalked pairs; the
    # census and each pair's polarity are pin_audit's section 2b, gated by PAIR_COVERAGE below).  Each row says whether the
    # hop lands straight or swapped; the end-to-end polarities the gateware needs are composed in the comments.
    # The reference in: the REF IN jack to the squarer's IN+ (IN- is AC-grounded: one leg, nothing to swap)
    ('REF IN J101 -> U101 IN+', ('J101', '1'), ('U101', r'^IN\+'), ('U101', r'^IN-')),
    # (rp17, no squarer: U101 not fitted) REF IN through R180 to OSCinP, and through R182 to REF_MON_P (L20)
    ('REF IN J101 -> U102 OSCinP (bypass, R180)', ('J101', '1'), (PLL, r'^OSCinP'), (PLL, r'^OSCinM')),
    ('REF_MON_P L20 <- REF IN (bypass, R182)', (F, 'L20'), ('J101', r'^In'), None),
    # CLK_MON: the first fan-out's Q3 to the clock detector's RFIN, its Q3_N to the CLK TP jack (two single-ended uses)
    ('U103 Q3 -> U1405 RFIN (CLK_MON_P, the detector)', ('U103', '7'), ('U1405', r'^RFIN'), ('J1403', r'^In')),
    ('U103 Q3_N -> J1403 CLK TP (CLK_MON_N)', ('U103', '6'), ('J1403', r'^In'), ('U1405', r'^RFIN')),
    # the buffer's OUT2 to the REFCLK TP jack (OUT2_N terminated; IN1 unused, both legs terminated)
    ('U104 OUT2_P -> J106 REFCLK TP', (LMK, '13'), ('J106', r'^In'), None),
    # the flip-flops' outputs: Q to the balun's pin 3 (the pod's 12:25 turn), to the GNSS sampler's D through the
    # injection's 330 ohm (straight), and to the tap switch's A0n (swapped: the tap switch is wired p/n-swapped on A, B
    # and C, like the RX mux)
    *[r for ff, t, smp, tap in ((FF_A, 'T201', 'U710', 'U712'), (FF_B, 'T301', 'U810', 'U812')) for r in (
        ('%s Q -> %s pin 3' % (ff, t), (ff, '11'), (t, r'^Secondary_3'), (t, r'^Secondary_Dot')),
        ('%s Q_N -> %s pin 5' % (ff, t), (ff, '10'), (t, r'^Secondary_Dot'), (t, r'^Secondary_3')),
        ('%s Q -> %s D (injection, straight)' % (ff, smp), (ff, '11'), (smp, r'^D_\d+$'), (smp, r'^D_N')),
        ('%s Q_N -> %s D_N (injection, straight)' % (ff, smp), (ff, '10'), (smp, r'^D_N'), (smp, r'^D_\d+$')),
        ('%s Q -> %s A0n (tap, swapped)' % (ff, tap), (ff, '11'), (tap, r'^A0n'), (tap, r'^A0p')),
        ('%s Q_N -> %s A0p (tap, swapped)' % (ff, tap), (ff, '10'), (tap, r'^A0p'), (tap, r'^A0n')))],
    # the loop-back between the two switches: the tap switch's B0 to the RX mux's B0, p to p (LOOPn_N on both: straight)
    *[r for tap, mux in (('U712', MUX0), ('U812', MUX1)) for r in (
        ('%s B0p -> %s B0p (straight)' % (tap, mux), (tap, '19'), (mux, r'^B0p'), (mux, r'^B0n')),
        ('%s B0n -> %s B0n (straight)' % (tap, mux), (tap, '18'), (mux, r'^B0n'), (mux, r'^B0p')))],
    # the GNSS samplers' outputs (100 nF a leg) to the RX mux's C port, swapped like its A and B ports
    *[r for smp, mux in (('U710', MUX0), ('U810', MUX1)) for r in (
        ('%s Q -> %s C0n (swapped)' % (smp, mux), (smp, '11'), (mux, r'^C0n'), (mux, r'^C0p')),
        ('%s Q_N -> %s C0p (swapped)' % (smp, mux), (smp, '10'), (mux, r'^C0p'), (mux, r'^C0n')))],
    # the fifth sampler's D from the monitor switch's common (D_N terminated)
    ('U1402 RFC -> U1403 D (SM_D)', ('U1403', '2'), ('U1402', r'^RFC'), None),
    # End to end (HD3SS3212: A0p <-> B0p / C0p and A0n <-> B0n / C0n inside, by SEL):
    #   loop-back, lane A:  U201 Q -> U712 A0n -> B0n -> LOOP0_P -> U711 B0n -> A0n -> RX0_P (Y5): Q lands on RX0_P,
    #                       straight (lane B the same through U812, U811 to RX1_P).  The FPGA inverts TX0/TX1 (the
    #                       swapped rows above), so Q carries the data as sent and RX sees it the right way up.
    #   GNSS, lane A:       U710 Q -> C0n -> A0n -> RX0_P: straight (U810 -> U811 -> RX1_P the same).
    #   injection:          U201 Q -> U710 D: straight.
    #   the fifth sampler:  U1403 Q_N -> RX2_P: swapped (the gateware negates the monitor's bits, as above).
]
# every complementary pin pair must be walked by a row above, or have a leg that reaches no pin (section 2b)
PAIR_COVERAGE = True
