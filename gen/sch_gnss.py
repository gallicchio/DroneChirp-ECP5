"""The GNSS sheet: the on-pod GNSS timing receiver (docs/gnss_timing/FRONTEND.md, GATEWARE.md; docs/REVB.md).

Two lanes, each beside its transmit flip-flop (lane 0 by channel A, lane 1 by channel B):

    GNSS in (an edge SMA; Prompt 45) -> ESD, 33 pF -> SAW0 -> LNA1 -> SAW1 -> LNA2 -> 10 dB pi-pad -> SAW2 -> LNA3 -> SAW3 -> LNA4
        -> 33 pF -> sampler D (NB7V52M on the ADCLK944's Q1 / Q3: the transmit flip-flops' own edges)
    the transmit flip-flop's Q and Q-bar -> 330 ohm (on the signal sheet) -> 1 nF -> 0.3 pF to ground -> 1.8 k
        -> the sampler's D and D-bar: the injection, about -20 dB of the GNSS noise, tau about 130 ps (FRONTEND.md 1.5)
    sampler Q, Q-bar -> 49.9 ohm pull-ups, 100 nF -> the RX mux's GNSS port; its loopback port from the 20 ohm taps;
        its common port -> 100 nF a leg -> the ECP5's DCU0 receiver RXn (1 k a leg to ground biases the switch, now that
        every port is AC-coupled: HD3SS3212 Figure 6; SEL low = loopback)

Shared: the LNAs' 2.8 V (LP5907-2.8 from +3V3, through a 50 mohm shunt the INA3221 U411 reads), the LNAs' PON from
GNSS_EN (an FPGA ball) into the LP5907's EN (the LNAs' PON pins tied to their supply), and the ZED-F9P's PPS in
through a 74LVC1G17 on +3V3 to an FPGA ball (PPS_F9P).

Every chip here is joined by pin NAME (sch_util.pin_to): the symbols are the parts agent's (gen/symbols.py), and the
names are the data sheets' (docs/research/REVB_PARTS.md).  NAMES below is the one place they are written.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sch_util as U
from sch_util import G, part, gnd, flag, W, J, label, note, title, series, down, up, pin_to, pins_to, series_net
from parts import PARTS

# The data sheets' pin names, by role (docs/research/REVB_PARTS.md).  GND names every ground pin.
NAMES = {
    "SAW": dict(key="SAFFB1G56AC0F0A", IN="IN", OUT="OUT", GND="GND"),
    "LNA": dict(key="BGA524N6", IN="AI", OUT="AO", VCC="VCC", PON="PON", GND="GND"),
    "MUX": dict(key="HD3SS3212", COM_P="A0p", COM_N="A0n", LOOP_P="B0p", LOOP_N="B0n", GNSS_P="C0p", GNSS_N="C0n",
                UNUSED=["A1p", "A1n", "B1p", "B1n", "C1p", "C1n", "RSVD1", "RSVD2"], SEL="SEL", OEN="OEn", VDD="VCC",
                GND="GND"),
    "LDO": dict(key="LP5907-2.8", VIN="IN", EN="EN", VOUT="OUT", GND="GND", NC=["NC"]),
    # DroneChirp-ECP5 (Jason, Prompt 45: "Not U.FL" in the field): the antenna inputs are edge SMAs, as REF IN and the
    # outputs; the samplers' input test points MMCX (docs/TELEMETRY.md item 9)
    "JACK": dict(key="SMA", SIG="In", GND="Ext"),
    "JACK_TP": dict(key="MMCX", SIG="In", GND="Ext"),
    "PPSJ": dict(key="GH2", SIG="SIG", GND="GND", MP="MP"),
    "FRAME": dict(key="SHIELD_GNSS", GND="GND"),
    "CLIP": dict(key="SHIELD_CLIP", GND="GND"),
}


def P(role, name):
    return NAMES[role][name]


def key(role):
    return NAMES[role]["key"]


class Grid:
    """Cells on the sheet, filled in reading order: each part centred in its own cell, its pins' stubs and labels
    inside it, so no two parts' stubs can meet (the sheet is joined by names, sch_util.pin_to)."""
    def __init__(self, x0, y0, cols, w=38.1, h=33.02):
        self.x0, self.y0, self.cols, self.w, self.h, self.k = x0, y0, cols, w, h, 0

    def at(self, span=1):
        if self.k % self.cols + span > self.cols:
            self.k += self.cols - self.k % self.cols
        r, c = divmod(self.k, self.cols)
        self.k += span
        return (U.kisch.snap(self.x0 + (c + span / 2.0) * self.w), U.kisch.snap(self.y0 + (r + 0.5) * self.h))

    def row(self):
        if self.k % self.cols:
            self.k += self.cols - self.k % self.cols

    def bottom(self):
        return self.y0 + (self.k // self.cols + (1 if self.k % self.cols else 0)) * self.h


def two(g, key, ref, a, b, **kw):
    x, y = g.at()
    return series_net(key, ref, x, y, a, b, **kw)


def chip(g, key, ref, by_name, span=2, value=None, **kw):
    x, y = g.at(span)
    pl = part(key, ref, x, y, value=value, **kw) if value else part(key, ref, x, y, **kw)
    pins_to(pl, key, by_name)
    return pl


def lane(L, x0, y0):
    """Lane L (0 or 1): references h01... with h = 7 (lane 0) or 8 (lane 1); nets G<L>_... ."""
    h = 7 + L
    n = lambda s: "G%d_%s" % (L, s)
    U.block(h * 100)
    ch = "AB"[L]
    title(x0, y0 - 12, "GNSS lane %d (antenna %d, beside channel %s's flip-flop): L1 front end, sampler, RX mux"
          % (L, L + 1, ch), size=2.2)
    g = Grid(x0, y0, 16)
    # the input: the jack, its ESD, the DC block; the frames
    chip(g, key("JACK"), "J%d01" % h, {P("JACK", "SIG"): n("JACK"), P("JACK", "GND"): "GND"}, span=1,
         value="GNSS %d" % (L + 1))
    two(g, "ESD", "D%d01" % h, n("JACK"), "GND")
    two(g, "C 33pF", "C%d01" % h, n("JACK"), n("N1"))
    g.row()
    for k in range(2):                                   # one can a compartment: the input half, the output half
        chip(g, key("FRAME"), "SH%d%02d" % (h, k + 1), {P("FRAME", "GND"): "GND"}, span=1,
             value="GNSS %d can %s" % (L + 1, "in" if k == 0 else "out"))
        for j in range(6):                               # its six clips (JLCPCB places them; the can clips on by hand)
            chip(g, key("CLIP"), "SH%d%d%d" % (h, k + 1, j + 1), {P("CLIP", "GND"): "GND"}, span=1)
    g.row()
    # four stages: SAW, matching L, LNA (its PON tied to its own supply), its ferrite and 100 nF + 10 pF; the pad
    node = n("N1")
    for st in range(4):
        chip(g, key("SAW"), "FL%d%02d" % (h, st + 1), {P("SAW", "IN"): node, P("SAW", "OUT"): n("S%d" % st),
                                                      P("SAW", "GND"): "GND"}, span=1)
        two(g, "L GNSS IN", "L%d%02d" % (h, st + 1), n("S%d" % st), n("A%d" % st))
        vcc = n("V%d" % st)
        chip(g, key("LNA"), "U%d%02d" % (h, st + 2), {P("LNA", "IN"): n("A%d" % st), P("LNA", "OUT"): n("O%d" % st),
                                                     P("LNA", "VCC"): vcc, P("LNA", "PON"): vcc, P("LNA", "GND"): "GND"},
             span=1)
        two(g, "FB600", "FB%d%02d" % (h, st + 1), "+2V8_GNSS", vcc)
        x, y = g.at()                                  # the LNA's own supply, after its ferrite: a power flag for ERC
        U.pwr_flag(x, y - 2.54)
        W((x, y - 2.54), (x, y + 2.54))
        U.S.label(x, y + 2.54, vcc, justify="left bottom", size=1.0)
        two(g, "C 100nF", "C%d%02d" % (h, 10 + 2 * st), vcc, "GND")
        two(g, "C 10pF", "C%d%02d" % (h, 11 + 2 * st), vcc, "GND")
        node = n("O%d" % st)
        if st == 1:                                    # the 10 dB pi-pad, thin film: shunt, series, shunt
            two(g, "R 95.3 TF", "R%d01" % h, node, "GND")
            two(g, "R 75 TF", "R%d02" % h, node, n("P"))
            two(g, "R 95.3 TF", "R%d03" % h, n("P"), "GND")
            node = n("P")
    two(g, "C 33pF", "C%d02" % h, node, n("D"))
    g.row()
    ynote = g.bottom()
    note(x0, ynote + 2, "Front end (FRONTEND.md 2.3): four Murata SAFFB1G56AC0F0A (1559-1606 MHz) and four Infineon "
         "BGA524N6 (19.6 dB, 0.55 dB NF): 73 dB, the 10 dB pad between the second and third (set for a 28 dB antenna; "
         "17 dB for 35 dB).  At the sampler: -9.8 dBm of noise, sigma 72 mV.  Shield compartment 1: SAW0 to LNA2; "
         "compartment 2: the pad to LNA4.  Each LNA's PON is tied to its own supply: GNSS_EN switches the LP5907.  "
         "GNSS %d in: the antenna's splitter port (the ZED-F9P powers the antenna through its own port; DC stops at the "
         "33 pF).  ESD 0.05 pF at the jack." % (L + 1), cols=120)
    g.k += 2 * g.cols
    # the sampler (the transmit flip-flop's part and bias: sch_signal.channel)
    nb = {"D": n("D"), "D_N": n("DB")}
    ff = U.part("NB7V52M", "U%d10" % h, *g.at(2))
    for pn, net in (("2", n("D")), ("3", n("DB")), ("11", n("Q")), ("10", n("QB")), ("15", n("RB")),
                    ("6", n("CK")), ("7", n("CKB")), ("12", "+2V5_SMP"), ("9", "GND"), ("EP", "GND"), ("16", "NC")):
        pin_to(ff, pn, net)
    for pn in ("1", "4", "5", "8", "13", "14"):
        pin_to(ff, pn, n("VT"))
    two(g, "C 100pF", "C%d20" % h, "+2V5_SMP", "GND")
    two(g, "C 100nF", "C%d21" % h, "+2V5_SMP", "GND")
    two(g, "R 49.9", "R%d10" % h, "+2V5_SMP", n("VT"))          # its bias: 49.9 over 150 from +2V5_SMP: 1.88 V
    two(g, "R 150", "R%d11" % h, n("VT"), "GND")
    two(g, "C 100nF", "C%d22" % h, n("VT"), "GND")             # (and its 100 pF at the pins: vt_decoupling below)
    two(g, "R 1k", "R%d12" % h, "+2V5_SMP", n("RB"))           # R-bar high: always run
    two(g, "C 100pF", "C%d23" % h, "CLK_S%d_P" % L, n("CK"))   # its clock: the ADCLK944's Q1 / Q3, 100 pF a leg
    two(g, "C 100pF", "C%d24" % h, "CLK_S%d_N" % L, n("CKB"))
    two(g, "R 49.9 TF", "R%d15" % h, "+2V5_SMP", n("Q"))      # its outputs' pull-ups, 100 nF to the mux
    two(g, "R 49.9 TF", "R%d16" % h, "+2V5_SMP", n("QB"))
    two(g, "C 100nF", "C%d30" % h, n("Q"), n("MQ"))
    two(g, "C 100nF", "C%d31" % h, n("QB"), n("MQB"))
    # the injection: from the signal sheet's 330 ohm at Q and Q-bar: 1 nF, 0.3 pF to ground, 1.8 k into D and D-bar
    for k, (sfx, dnode) in enumerate((("P", n("D")), ("N", n("DB")))):
        inj = n("INJ" + sfx)
        two(g, "C 1nF C0G", "C%d%02d" % (h, 25 + k), "INJ%d_%s" % (L, sfx), inj)
        two(g, "C 0.3pF", "C%d%02d" % (h, 27 + k), inj, "GND")
        two(g, "R 1.8k", "R%d%02d" % (h, 13 + k), inj, dnode)
    # the RX mux
    # (layout agent 7's swap helper, 2026-11-26, rp8: the twist check) its channel's p and n legs are swapped on A, B and
    # C, as U?12's are: the part is a pair of identical pass gates, and at rot 270 its n pins lie on the side the FPGA's
    # P balls (Y5, Y7), the loop line's P leg and the sampler's Q come from, so RX0/RX1, the loop lines and the sampler
    # outputs all run straight.  Every pass gate joins the same legs as before: no polarity change
    m = dict(COM_P=n("MUX_N"), COM_N=n("MUX_P"), LOOP_P="LOOP%d_N" % L, LOOP_N="LOOP%d_P" % L,
             GNSS_P=n("MQB"), GNSS_N=n("MQ"), SEL="RX_SEL", OEN="GND", VDD="+3V3", GND="GND")
    by_name = {P("MUX", r): net for r, net in m.items()}
    by_name.update({nm: "NC" for nm in NAMES["MUX"]["UNUSED"]})
    chip(g, key("MUX"), "U%d11" % h, by_name, span=2)
    two(g, "C 100nF", "C%d32" % h, "+3V3", "GND")
    two(g, "C 100pF", "C%d33" % h, "+3V3", "GND")
    # (tap helper, 2026-11-26; PARITY P28 option Y) the loopback's own switch at the flip-flop (gen/placement.ff_legs
    # stands it on the bottom under the balun, beside the taps' blocks): A from the 20 ohm taps' 100 nF (LOOP?_T), B on to
    # this lane's RX mux's B port (LOOP?_P/N, the long line), C into 49.9 ohm a leg to ground.  RX_SEL low: A-B, the
    # loopback, as the RX mux; RX_SEL high (flight, the sampler): A-C, so each Q node carries a short terminated stub
    # instead of the open loop line (S2d: the open line dipped the transmit band about 5 dB at 0.8-1.9 GHz)
    # (switch helper, 2026-11-26, as the pod's gen/sch_gnss.lane) its channel's p and n legs are swapped (A0p/B0p carry
    # the N leg, C0p its dummy): the part is a pair of identical pass gates, and on the bottom (mirrored, turned 270 so
    # the A pins face the taps' blocks) A0p lies west of A0n, so this puts each tap's pin on its own side, Q's east,
    # with no crossing (gen/placement.ff_legs)
    # (netlist rp13, 2026-12-01; strategy review A5) on +3V3_RF, not the buck's +3V3: this switch's on-resistance (5 ohm
    # typical, 8 maximum) is in the level-setting node, 0.021 dB an ohm, so its supply is the quiet regulated rail.  The
    # RX mux U?11, outside that node, stays on +3V3.  SEL (RX_SEL, an FPGA ball on +3V3) may then stand up to 0.14 V
    # above this VCC at the tolerance corner: inside its absolute maximum (VCC + 0.5 V, hd3ss3212.txt:278)
    dm = dict(COM_P="LOOP%d_T_N" % L, COM_N="LOOP%d_T_P" % L, LOOP_P="LOOP%d_N" % L, LOOP_N="LOOP%d_P" % L,
              GNSS_P=n("LDUM_N"), GNSS_N=n("LDUM_P"), SEL="RX_SEL", OEN="GND", VDD="+3V3_RF", GND="GND")
    by_name = {P("MUX", r): net for r, net in dm.items()}
    by_name.update({nm: "NC" for nm in NAMES["MUX"]["UNUSED"]})
    chip(g, key("MUX"), "U%d12" % h, by_name, span=2)
    two(g, "C 100nF", "C%d37" % h, "+3V3_RF", "GND")
    two(g, "R 49.9", "R%d20" % h, n("LDUM_P"), "GND")
    two(g, "R 49.9", "R%d21" % h, n("LDUM_N"), "GND")
    # DroneChirp-ECP5: the common port AC-coupled to the ECP5's receiver (100 nF a leg), and the switch's own bias: all
    # three ports are now AC-coupled, so the HD3SS3212 is biased at 0 V through 1 k a leg (its data sheet's Figure 6 and
    # Table 2: "RBIAS ... 1 kOhm", "VBIAS can be GND"; common mode 0-2 V)
    two(g, "C 100nF", "C%d34" % h, n("MUX_P"), "RX%d_P" % L)
    two(g, "C 100nF", "C%d35" % h, n("MUX_N"), "RX%d_N" % L)
    two(g, "R 1k", "R%d17" % h, n("MUX_P"), "GND")
    two(g, "R 1k", "R%d18" % h, n("MUX_N"), "GND")
    # the sampler's input test point (docs/TELEMETRY.md item 9): 1 k at D (-26 dB, 0.21 dB while probed), a DC block
    # (D sits at 1.88 V), an MMCX
    two(g, "R 1k", "R%d19" % h, n("D"), n("TPR"))
    two(g, "C 33pF", "C%d36" % h, n("TPR"), n("TP"))
    chip(g, key("JACK_TP"), "J%d02" % h, {P("JACK_TP", "SIG"): n("TP"), P("JACK_TP", "GND"): "GND"}, span=1,
         value="GNSS %d TP" % (L + 1))
    g.row()
    # this lane's hierarchical labels, each on a short wire carrying its local label
    for net, shape in (("CLK_S%d_P" % L, "input"), ("CLK_S%d_N" % L, "input"), ("INJ%d_P" % L, "input"),
                       ("INJ%d_N" % L, "input"), ("LOOP%d_T_P" % L, "input"), ("LOOP%d_T_N" % L, "input"),
                       ("RX%d_P" % L, "output"), ("RX%d_N" % L, "output")):
        x, y = g.at()
        W((x - 10.16, y), (x + 5.08, y))
        label(x - 10.16, y, net)
        U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)
    g.row()
    note(x0, g.bottom() + 2, "Sampler (FRONTEND.md 2.4, I4-I7): an NB7V52M clocked by the transmit flip-flops' own "
         "edges (the second ADCLK944, U1401: Q0 for lane 0, Q1 for lane 1), D from LNA4, D-bar at AC ground; the flip-flops' bias (49.9 "
         "over 150 ohm, 1.88 V); R-bar high; Q and Q-bar through 49.9 ohm pull-ups (the ECP5 receiver's 50 ohm AC load gives 200 mV "
         "a leg) and 100 nF.  Injection (1.5): Q and Q-bar of the transmit flip-flop through 330 ohm at its Q node, 1 nF, "
         "0.3 pF to ground (tau about 130 ps with 330 || 1.8 k and the pads) and 1.8 k into D (25 ohm: the LNA's 50 || the "
         "termination) and D-bar (50 ohm): about 7.5 mV against the noise's 72 mV sigma, -20 dB; DNP the two 1.8 k to "
         "remove it.  RX mux (TI HD3SS3212, one a lane, its second channel unused): RX_SEL low (the pod's 10 k "
         "pull-down: today's bitstreams) connects A to B, the 20 ohm loopback tap; high, A to C, the sampler.  Its common "
         "port goes to the ECP5's receiver through 100 nF a leg (its internal 50 ohm terminates it; 32 kHz high-pass), and "
         "with every port AC-coupled the switch is biased at 0 V by 1 k a leg (HD3SS3212 Figure 6, Table 2; 0.4 dB of "
         "the signal).  Both switches (U%d11, U%d12) are wired with the channel's p and n legs swapped on A, B and C, "
         "so every pair runs straight on the board; each pass gate joins the same two legs, so no polarity changes."
         % (h, h), cols=120)
    return g.bottom() + 30


def shared(x0, y0):
    U.block(900)
    title(x0, y0 - 12, "GNSS: the LNAs' supply and enable, the mode line, the ZED-F9P's PPS", size=2.2)
    g = Grid(x0, y0, 5)
    by_name = {P("LDO", "VIN"): "+3V3", P("LDO", "EN"): "GNSS_LDO_EN", P("LDO", "VOUT"): "ISNS_GNSS", P("LDO", "GND"): "GND"}
    by_name.update({nm: "NC" for nm in NAMES["LDO"]["NC"]})
    chip(g, key("LDO"), "U901", by_name, span=2)
    two(g, "C 1uF", "C901", "+3V3", "GND")
    two(g, "C 1uF", "C902", "ISNS_GNSS", "GND")
    two(g, "R 0.05 SNS", "R901", "ISNS_GNSS", "+2V8_GNSS")
    two(g, "C 1uF", "C903", "+2V8_GNSS", "GND")
    x, y = g.at()
    U.pwr_flag(x, y - 5.08)
    W((x, y - 5.08), (x, y))
    flag("+2V8_GNSS", x, y)
    two(g, "R 2.2k", "R902", "GNSS_EN", "GNSS_LDO_EN")
    two(g, "R 10k", "R903", "GNSS_LDO_EN", "GND")
    two(g, "R 10k", "R907", "RX_SEL", "GND")
    g.row()
    # DroneChirp-ECP5 (docs/research/STORAGE_AND_F9P_LINK.md 3): F9P A's JST-GH 6: 1 its Qwiic 3.3 V (sensed), 2 SDA,
    # 3 SCL, 4 GND, 5 TIMEPULSE, 6 GND; the I2C buffer on the I/O sheet (F9P B's connector and buffer there too)
    x, y = g.at()
    jf = U.part("GH6", "J901", x, y, value="ZED-F9P A")
    U.pins_to_bars(jf, "GH6", {"Pin_1": "F9PA_3V3", "Pin_2": "F9PA_SDA_J", "Pin_3": "F9PA_SCL_J", "Pin_4": "GND",
                               "Pin_5": "F9P_PPS_IN", "Pin_6": "GND", "MountPin": "GND"}, rail_len=20.32)
    two(g, "ESD", "D901", "F9P_PPS_IN", "GND")
    two(g, "R 100", "R904", "F9P_PPS_IN", "F9P_PPS_BUF")
    two(g, "R 100k", "R905", "F9P_PPS_BUF", "GND")
    x, y = g.at()
    buf = part("LVC1G17", "U902", x, y)
    for pn, net in (("1", "NC"), ("2", "F9P_PPS_BUF"), ("3", "GND"), ("4", "F9P_PPS_OUT"), ("5", "+3V3")):
        pin_to(buf, pn, net)
    two(g, "C 100nF", "C904", "+3V3", "GND")
    two(g, "R 22", "R906", "F9P_PPS_OUT", "PPS_F9P")
    g.row()
    for net, shape in (("ISNS_GNSS", "output"), ("GNSS_EN", "input"), ("RX_SEL", "input"), ("PPS_F9P", "output"),
                       ("F9PA_3V3", "bidirectional"), ("F9PA_SDA_J", "bidirectional"), ("F9PA_SCL_J", "bidirectional")):
        x, y = g.at()
        W((x - 10.16, y), (x + 5.08, y))
        label(x - 10.16, y, net)
        U.S.hlabel(x + 5.08, y, net, shape=shape, rot=0)
    g.row()
    note(x0, g.bottom() + 2, "+2V8_GNSS: the eight BGA524N6s (2.6-5 mA each, 40 mA at most; 2.8 V is their characterised "
         "point) from an LP5907-2.8 on +3V3, through the 50 mohm shunt U411's channel 3 reads (1 mA LSB).  GNSS_EN (the FPGA): "
         "high = the LNAs on (FRONTEND.md I3), by the LP5907's EN through 2.2 k, 10 k to "
         "ground (an unconfigured FPGA leaves them off); each LNA's PON is tied to its "
         "supply, since the BGA524N6's PON may not exceed VCC + 0.3 V, VCC off included.  On in about 0.3 ms.  RX_SEL "
         "(the FPGA): 10 k to ground, loopback by default.  The ZED-F9P's TIMEPULSE (3.3 V CMOS, rising on the GPS second, 30 ns "
         "rms) on a JST-GH, buffered on +3V3 to the FPGA's PPS_F9P (FRONTEND.md I8); the GPSDO's PPS stays on PPS IN "
         "(PPS_GPSDO).  The 74LVC1G17's input tolerates 5 V with its supply off.", cols=90)
    return g.bottom()


def vt_decoupling(x0, y0):
    """(Layout agent 8's P30 VT helper, 2026-11-27; docs/SIMULATION_PLAN.md 5, the P30 addition) each sampler's VT is
    part of the chain's output (the NB7V52M terminates D, D-bar and CLK in 50 ohm to it), so it is decoupled at the pins:
    a 100 pF within 1 mm of the VT pins, both lanes (C?29), beside the 100 nF C?22; and on lane 1 a second at VTCLK-bar
    (pin 8, C839), whose island the CLK pair cuts off on F.Cu, at that island's via.  Drawn last on the sheet, so no
    other item's id moves (tools/kisch numbers them in order)."""
    title(x0, y0 - 12, "The samplers' VT decoupling at the pins (P30)", size=2.2)
    g = Grid(x0, y0, 5)
    for L, ref in ((0, "C729"), (1, "C829"), (1, "C839")):
        two(g, "C 100pF", ref, "G%d_VT" % L, "GND")
    g.row()
    note(x0, g.bottom() + 2, "VT (U710 / U810 pins 1, 4, 5, 8, 13, 14) carries D's signal: each 100 pF stands within 1 mm "
         "of the VT pins on the top layer (SIMULATION_PLAN.md 5, P30); C839 at lane 1's pin 8, whose VT island the "
         "CLK pair walls off on the top layer, beside that island's via.", cols=90)


def build(S):
    U.begin(S, 700)
    U.S.text(20, 20, "GNSS timing receiver: two L1 front ends, their samplers on the transmit clock, the RX muxes",
             size=3.0, bold=True)
    y = lane(0, 30.48, 50.8)
    lane(1, 30.48, y)
    yb = shared(698.5, 50.8)
    vt_decoupling(698.5, yb + 50.8)
