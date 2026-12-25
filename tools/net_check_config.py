"""DroneChirp-ECP5's paths for tools/net_check.py (forked; the checker is meant to be shared, PARITY item X1).

Each path is a signal's route through the schematic, end to end, as docs/INTERFACES.md and PLAN.md describe it; the
checker walks it on hardware/checks/netlist.net.  A hop is (ref, pin) or (ref, pin, via): via is a regular expression
a part on the way into that hop must match as "REF VALUE" (a DC block, a series resistor, a pull-up's value).  A
pin "=FUNC" is named by its function; ("=NET", name) is a net.  The FPGA's balls come from build/fpga_pins.json by
signal name (ball()), so a phase 2 permutation (gen/fpga.py) moves the paths with it, and the checker's FPGA section
holds the netlist, the pin plan and the LPF to one another.

Written 2026-11-25 from the pod's rev B paths: the pod's ended at its SYZYGY connector J1 (TX_EN, PPS, SYZYGY I2C,
P2C_CLK, the GNSS RX selects and sampler outputs, TELEM, the F9P links); here they end at FPGA balls or at the parts
that replaced the Brain-1 (gen/sch_io.py, gen/sch_telem.py, gen/sch_gnss.py, gen/sch_fpga.py, gen/sch_power.py).
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import levels as LV                                  # noqa: E402  (the rows' series parts)
import bank as SB                                    # noqa: E402  (the band switches' pins)

NETLIST = os.path.join("hardware", "checks", "netlist.net")
FPGA_REF = "U1001"
PLAN = json.load(open(os.path.join(ROOT, "build", "fpga_pins.json")))
FPGA = dict(ref=FPGA_REF, pins=os.path.join("build", "fpga_pins.json"), lpf=os.path.join("gateware", "dronechirp_ecp5.lpf"),
            # signals the plan assigns to balls the board ties off on purpose (gen/fpga.py, docs/INTERFACES.md 2)
            tied={"DCU1_CH1_RX_P": (r"^GND$", "DCU1 ch1 unused: RX grounded"),
                  "DCU1_CH1_RX_N": (r"^GND$", "DCU1 ch1 unused: RX grounded"),
                  "DCU1_CH1_TX_P": (r"^unconnected-", "DCU1 ch1 unused: TX open"),
                  "DCU1_CH1_TX_N": (r"^unconnected-", "DCU1 ch1 unused: TX open")})

# the eMMC's symbol draws only the balls this board uses (gen/symbols_board.emmc153, "the rest are NC/RFU"): the
# balls the datasheet's Table 2 names must all have nets; the rest of the JEDEC FBGA-153's balls are NC/RFU
NC_PADS = {"U1505": dict(source=os.path.join("datasheets", "txt", "femdrw128g.txt"), lines=(240, 330),
                         pattern=r"^\s+([A-P]\d{1,2})\s+(VCCQ|VCC|VSS|VDDi|DAT\d|RSTN|CMD|DS|CLK)\b", min_named=30)}

DC = r"^C\d+ 100nF$"                                 # the transceivers' and REFCLKs' DC blocks
DNP_OK = set()                                       # the paths that may cross a DNP part (an unfitted option)


def ball(sig):
    """The FPGA's (ref, ball) for a signal of the pin plan."""
    return (FPGA_REF, PLAN["assign"][sig])


def fb(sig, via=None):
    return ball(sig) + ((via,) if via else ())


def bank_paths():
    """Each channel's four rows, flip-flop to jack (the pod's rev B rows, unchanged here): the balun, the incoming
    PE42540 (U?06) from RFC (13) to the row's throw, the row's series parts in order (gen/levels.row_items: the LC
    sections' series steps, then the integrated parts through their in and out pins, gen/bank.INLINE_PARTS), the
    outgoing PE42540 (U?07) from its throw to RFC, the stub section's series inductors (gen/levels.stub_items), the
    PE43711 (U?04, RF1 5 to RF2 14), the jack.  And the band select from the pMCU: V1 (29) and V2 (30) at both switches,
    V1 through the 74LVC2G14 (U?08) to the outgoing one."""
    out = {}
    for ch, h in (("A", 2), ("B", 3)):
        for key in SB.ORDER:
            p1, p2, _ = SB.CHANNELS[ch][key]
            seq = [("U%d01" % h, "11"), ("T%d01" % h, "3"), ("T%d01" % h, "1"), ("U%d06" % h, SB.SW_RFC), ("U%d06" % h, p1)]
            for it in LV.row_items(key, h):
                if it[0] in ("S", "T"):
                    seq += [(it[2], "1"), (it[2], "2")]
                elif it[0] in ("X", "X3"):
                    seq += [(it[2], SB.INLINE_PARTS[it[1]][0]), (it[2], SB.INLINE_PARTS[it[1]][1])]
            seq += [("U%d07" % h, p2), ("U%d07" % h, SB.SW_RFC)]
            for it in LV.stub_items(h * 100):
                if it[0] == "S":
                    seq += [(it[2], "1"), (it[2], "2")]
            seq += [("U%d04" % h, "5"), ("U%d04" % h, "14"), ("J%d01" % h, "1")]
            out["ch %s out, row %s" % (ch, key)] = seq
        v1, v2 = {"A": ("24", "3"), "B": ("22", "31")}[ch]
        out["ch %s band V1" % ch] = [("U407", v1), ("U%d06" % h, SB.SW_V1)]
        out["ch %s band V1 inverted" % ch] = [("U407", v1), ("U%d08" % h, "1"), ("U%d08" % h, "6"), ("U%d07" % h, SB.SW_V1)]
        out["ch %s band V2" % ch] = [("U407", v2), ("U%d06" % h, SB.SW_V2)]
        out["ch %s band V2, SW2" % ch] = [("U407", v2), ("U%d07" % h, SB.SW_V2)]
    return out


def channel_paths():
    """The transmit lanes (docs/INTERFACES.md 2, PLAN.md 3.1): DCU0 ch0 TX to flip-flop A (U201), ch1 TX to B (U301),
    100 nF a leg; each flip-flop clocked by the first ADCLK944 (U103 Q0 / Q2); its reset from TX_EN AND the pMCU's
    FF_EN through the 74LVC1G08 (U?02); Q-bar to the balun; the detector behind the attenuator's RF1; the TPs."""
    out = {}
    for ch, h, lane, q, ffen in (("A", 2, "TX0", ("15", "14"), "8"), ("B", 3, "TX1", ("10", "9"), "9")):
        U = lambda n, h=h: "U%d%02d" % (h, n)
        # (layout agent 7's swap helper, 2026-11-26, rp8) P/N swapped at the blocks' entries: TXn_P into D-bar
        out["ch %s data (%s)" % (ch, lane)] = [fb(lane + "_P"), (U(1), "3", DC), (U(1), "2"), fb(lane + "_N", DC)]
        out["ch %s clock" % ch] = [("U103", q[0]), (U(1), "6"), (U(1), "7"), ("U103", q[1])]
        out["ch %s out-bar" % ch] = [(U(1), "10"), ("T%d01" % h, "5")]
        out["ch %s enable" % ch] = [fb("TX_EN"), (U(2), "1"), (U(2), "4"), (U(1), "15")]
        out["ch %s enable, pMCU" % ch] = [("U407", ffen), (U(2), "2")]
        out["ch %s detector" % ch] = [(U(4), "5"), (U(3), "1"), (U(3), "10"), ("U407", {"A": "13", "B": "14"}[ch])]
        out["ch %s FF TP" % ch] = [(U(1), "11"), ("J140%d" % (h + 2), "1", r"^R\d+ 1k$")]
        out["ch %s OUT TP" % ch] = [(U(4), "5"), ("J140%d" % (h + 4), "1", r"^R\d+ 1k$")]
    out["TX_EN pull-down"] = [fb("TX_EN"), ("=NET", "GND", r"^R\d+ 10k$")]
    out["TX_EN to the pMCU"] = [fb("TX_EN"), ("U407", "34")]
    out["TX2 to its MMCXs (DCU1 ch0)"] = [("J1003", "1"), fb("TX2_P", DC), fb("TX2_N"), ("J1004", "1", DC)]
    return out


def gnss_paths():
    """The GNSS timing receiver (gen/sch_gnss.py), lanes 0 and 1 (references 7xx and 8xx): the front end from its
    SMA through SAW, LNA, SAW, LNA, the pi pad, SAW, LNA, SAW, LNA to the sampler's D; the sampler's clock from the
    second ADCLK944 (U1401 Q0 / Q1); its outputs through 100 nF to the HD3SS3212's C0 pair, the mux's A0 pair through
    100 nF to the FPGA's RX lane (DCU0 ch0 / ch1, PLAN.md 3.1: AC coupling after each mux), 1 k a leg to ground on the
    mux's side; the channel's loopback through its 20 ohm taps and 100 nF to the mux's B0 pair; the injection from the
    transmit flip-flop through 330 ohm, 1 nF and 1.8 k into D and D-bar; the mux select and the LNAs' enable from the
    FPGA; the MMCX test point."""
    out = {}
    for lane, (g, ff, rx, ck) in enumerate((("7", "U201", "RX0", ("15", "14")), ("8", "U301", "RX1", ("12", "11")))):
        U, FL = (lambda n, g=g: "U%s%02d" % (g, n)), (lambda n, g=g: "FL%s%02d" % (g, n))
        fe = [("J%s01" % g, "1")]
        for k in range(4):                                     # SAW k+1 (in 1, out 4), then LNA k+2 (in 5, out 3)
            fe += [(FL(k + 1), "1"), (FL(k + 1), "4"), (U(k + 2), "5"), (U(k + 2), "3")]
        out["GNSS %d front end" % lane] = fe + [(U(10), "2")]
        out["GNSS %d sampler clock" % lane] = [("U1401", ck[0]), (U(10), "6"), (U(10), "7"), ("U1401", ck[1])]
        # (layout agent 7's swap helper, 2026-11-26, rp8) U?11 wired P/N-swapped on A, B and C, as U?12: Q into C0n (14)
        # and out of A0n (4) to RXn_P; Q-bar through C0p / A0p (15 / 3)
        out["GNSS %d sampler out (%s)" % (lane, rx)] = [(U(10), "11"), (U(11), "14"), (U(11), "4"), fb(rx + "_P", DC), fb(rx + "_N"),
                                                        (U(11), "3", DC), (U(11), "15"), (U(10), "10")]
        out["GNSS %d mux bias" % lane] = [(U(11), "4"), ("=NET", "GND", r"^R\d+ 1k$")]
        out["GNSS %d mux bias N" % lane] = [(U(11), "3"), ("=NET", "GND", r"^R\d+ 1k$")]
        # (tap helper, 2026-11-26; P28 option Y) through the loopback's own switch U?12 at the flip-flop (A0 to B0), then
        # this lane's RX mux's B0 pair; with RX_SEL high the switch's C0 pair ends the taps in 49.9 ohm a leg
        # (switch helper, 2026-11-26) U?12's channel is wired P/N-swapped, as the pod's (gen/sch_gnss.py): Q into A0n
        # (pin 4) and out of B0n (18), Q-bar through A0p / B0p (3 / 19); the dummies on C0n / C0p (14 / 15)
        # (rp8) and U?11 the same way: the loop line's P leg into B0n (18), out of A0n (4)
        out["ch %s loopback" % "AB"[lane]] = [(ff, "11"), (U(12), "4", r"^C\d+ 100nF$"), (U(12), "18"), (U(11), "18"),
                                              (U(11), "4"), fb(rx + "_P"), fb(rx + "_N"), (U(11), "3"), (U(11), "19"),
                                              (U(12), "19"), (U(12), "3"), (ff, "10", r"^C\d+ 100nF$")]
        out["ch %s loopback load" % "AB"[lane]] = [(ff, "11"), (U(12), "4", r"^C\d+ 100nF$"), (U(12), "14"),
                                                   ("=NET", "GND", r"^R\d+ 49.9$")]
        out["ch %s loopback load N" % "AB"[lane]] = [(ff, "10"), (U(12), "3", r"^C\d+ 100nF$"), (U(12), "15"),
                                                     ("=NET", "GND", r"^R\d+ 49.9$")]
        out["ch %s loopback select" % "AB"[lane]] = [fb("RX_SEL"), (U(12), "9")]
        out["GNSS %d injection" % lane] = [(ff, "11"), (U(10), "2", r"^R\d+ 1.8k$"), (U(10), "3"), (ff, "10", r"^R\d+ 1.8k$")]
        out["GNSS %d RX select" % lane] = [fb("RX_SEL"), (U(11), "9")]
        out["GNSS %d TP" % lane] = [("J%s02" % g, "1"), (U(10), "2", r"^R\d+ 1k$")]
    out["RX_SEL pull-down"] = [fb("RX_SEL"), ("=NET", "GND", r"^R\d+ 10k$")]
    out["GNSS LNAs' enable"] = [fb("GNSS_EN"), ("U901", "3")]
    return out


def clock_paths():
    """The clock chain (docs/INTERFACES.md 2): REF IN through its 6 dB pad and 100 nF into the LTC6957-1 (U101), OUT1
    AC-coupled into the LMX2572's OSCin (U102), RFoutA into the first ADCLK944 (U103), its Q1 into the second (U1401),
    whose Q0, Q1, Q2 clock the three samplers; Q3 of the first to the 5 GHz detector and the CLK TP.  RFoutB (312.5 MHz)
    AC-coupled into the MC100EP196B (U105), its output AC-coupled into the LMK1D1204's IN0 (U104); OUT0 to DCU0's
    REFCLK, OUT1 to P2C_CLK, OUT3 to DCU1's REFCLK, all 100 nF a leg, OUT2 to the REFCLK TP.  The LTC6957-1's OUT2 to
    REF_MON.  The delay chip's word, latch and overrides from the FPGA, each through its resistor (PLAN.md 7)."""
    out = {
        # (rp17, no squarer) U101 not fitted: REF IN through R180 to OSCinP, OSCinM to AC ground through R181 and IN-'s
        # 100 nF; R182 takes the same node on to REF_MON
        "reference (the bypass)": [("J101", "1"), ("C101", "2"), ("R180", "2"), ("U102", "8", r"^C\d+ 100nF$")],
        "reference, OSCinM at AC ground (R181)": [("U102", "9"), ("C106", "1"), ("R181", "1"), ("=NET", "GND", r"^C102 100nF$")],
        "reference detector (DET_REF)": [("C101", "2"), ("U1404", "1"), ("U1404", "10"), ("U1407", "=AIN1")],
        "REF TP": [("R180", "2"), ("J1402", "1", r"^R\d+ 1k$")],
        # (layout agent 7's swap helper, 2026-11-26, rp8) REF_MON crossed at its blocks' exits (OUT2+ to REF_MON_N);
        # U105's pairs both swapped (RFoutB+ into IN-bar, Q-bar out to IN0_P); the monitor clock crossed at its blocks
        "REF_MON from the bypass (R182)": [("R180", "2"), ("R182", "2"), fb("REF_MON_P", DC)],
        "REF_MON_N at the bias, AC-grounded": [fb("REF_MON_N"), ("C1425", "1"), ("=NET", "GND", r"^R1419 150$")],
        "bit clock": [("U102", "23"), ("U103", "1"), ("U103", "4"), ("U102", "22")],
        "second fan-out": [("U103", "12"), ("U1401", "1"), ("U1401", "4"), ("U103", "11")],
        "clock detector (DET_CLK)": [("U103", "7"), ("U1405", "1"), ("U1405", "10"), ("U1407", "=AIN2")],
        "CLK TP": [("U103", "6"), ("J1403", "1", r"^R\d+ 470$")],
        "RFoutB to the delay chip": [("U102", "19"), ("U105", "5", r"^C\d+ "), ("U105", "4"), ("U102", "18", r"^C\d+ ")],
        "the delay chip to the LMK1D1204": [("U105", "20"), ("U104", "6", r"^C\d+ "), ("U104", "7"), ("U105", "21", r"^C\d+ ")],
        "REFCLK (DCU0)": [("U104", "9"), fb("REFCLK_P", DC), fb("REFCLK_N"), ("U104", "10", DC)],
        "REFCLK1 (DCU1)": [("U104", "15"), fb("REFCLK1_P", DC), fb("REFCLK1_N"), ("U104", "16", DC)],
        "P2C_CLK": [("U104", "11"), fb("P2C_CLK_P", DC), fb("P2C_CLK_N"), ("U104", "12", DC)],
        "P2C_CLK termination": [fb("P2C_CLK_P"), ("=NET", "P2C_CLK_N", r"^R\d+ 49.9$")],
        "REF_MON termination": [fb("REF_MON_P"), ("=NET", "REF_MON_N", r"^R\d+ 49.9$")],
        "REFCLK TP": [("U104", "13"), ("J106", "1", r"^R\d+ 470$")],
        "REFBUF_SEL": [("U407", "48"), ("U104", "2")],
        "Vtune buffer": [("U102", "35"), ("U1406", "3", r"^R\d+ 100k$"), ("U1406", "1"), ("U1407", "=AIN0", r"^R\d+ 1k$")],
        # (2026-11-27, item 4 F1) the FTUNE node's 10 k goes to the pMCU's PA6 (ADC IN6), no longer U1407's AIN3
        "FTUNE to the ADC": [("U105", "17"), ("U407", "17", r"^R\d+ 10k$")],
    }
    # the delay word from its TCA6416A U107 beside the chip (2026-11-25: off the FPGA's balls, the coordinator): P00-P07,
    # P10, P11 straight to D0-D9; P12-P14 to LEN/SETMIN/SETMAX through 1 k (2.2 k to ground at the chip's side); P15 to
    # FTUNE through the DNP 4.7 k; the expander on the FPGA-pMCU bus
    dpin = {0: "23", 1: "25", 2: "26", 3: "27", 4: "29", 5: "30", 6: "31", 7: "32", 8: "1", 9: "2"}
    epin = {k: str(k + 1) for k in range(8)}
    epin.update({8: "10", 9: "11"})
    for k, pin in dpin.items():
        out["DLY_D%d" % k] = [("U107", epin[k]), ("U105", pin)]
    for sig, ep, pin in (("DLY_LEN", "12", "10"), ("DLY_SETMIN", "13", "11"), ("DLY_SETMAX", "14", "12")):
        out[sig] = [("U107", ep), ("U105", pin, r"^R\d+ 1k$")]
        out[sig + " pull-down"] = [("U105", pin), ("=NET", "GND", r"^R\d+ 2.2k$")]
    out["DLY_FTUNE (optional level)"] = [("U107", "15"), ("U105", "17", r"^R\d+ 4.7k$")]
    DNP_OK.add("DLY_FTUNE (optional level)")         # its 4.7 k is DNP (docs/INTERFACES.md 2)
    out["delay expander SDA"] = [fb("PMCU_SDA"), ("U107", "20")]
    out["delay expander SCL"] = [fb("PMCU_SCL"), ("U107", "19")]
    # the pMCU's PLL and attenuator lines (the pod's, unchanged)
    for name, mcu, dev in (("PLL_CE", "43", ("U102", "1")), ("PLL_SYNC", "44", ("U102", "5")), ("PLL_CSB", "38", ("U102", "24")),
                           ("PLL_MUXOUT", "41", ("U102", "20")), ("PLL_SYSREFREQ", "47", ("U102", "28")),
                           ("SPI_SCK", "39", ("U102", "16")), ("SPI_MOSI", "27", ("U102", "17")),
                           ("SPI_SCK, attenuators", "39", ("U204", "17")), ("SPI_MOSI, attenuator B", "27", ("U304", "18")),
                           ("ATTA_LE", "40", ("U204", "16")), ("ATTB_LE", "42", ("U304", "16")), ("REF_FILTA", "30", ("U101", "1"))):
        out[name] = [("U407", mcu), dev]
    return out


def monitor_paths():
    """The fifth sampler (docs/TELEMETRY.md item 10, docs/INTERFACES.md 6): each channel's post-filter line (the
    attenuator's RF1) through a 470 ohm tap and 10 nF to the absorptive PE42540 U1402 (RF1 channel A, RF2 channel B),
    its RFC through 10 nF into the NB7V52M U1403's D, clocked by U1401's Q2, its Q pair through 100 nF to DCU1 ch0 RX
    (RX2).  MON_SEL drives V1 (10 k down: channel A); V2 is grounded (gen/bank.CODE: V1 low, V2 low = RF1)."""
    rf1, rf2 = SB.SW_THROWS["RF1"], SB.SW_THROWS["RF2"]
    return {
        "monitor tap A": [("U204", "5"), ("U1402", rf1, r"^R\d+ 470$")],
        "monitor tap B": [("U304", "5"), ("U1402", rf2, r"^R\d+ 470$")],
        "monitor sampler": [("U1402", SB.SW_RFC), ("U1403", "2", r"^C\d+ 10nF$")],
        # (layout agent 7's swap helper, 2026-11-26, rp8) the clock crossed at its blocks' entries (Q2 into CLK-bar),
        # the outputs at their blocks' exits (Q to RX2_N)
        "monitor sampler clock": [("U1401", "10"), ("U1403", "7"), ("U1403", "6"), ("U1401", "9")],
        "monitor sampler out (RX2)": [("U1403", "11"), fb("RX2_N", DC), fb("RX2_P"), ("U1403", "10", DC)],
        # (2026-11-27, item 4 M1) MON_SEL from U107's P16 (the FPGA-pMCU bus's TCA6416A), no longer an FPGA ball
        "MON_SEL": [("U107", "=P16"), ("U1402", SB.SW_V1)],
        "MON_SEL pull-down": [("U1402", SB.SW_V1), ("=NET", "GND", r"^R\d+ 10k$")],
        "monitor switch V2 low": [("U1402", SB.SW_V2), ("=NET", "GND")],
    }


def io_paths():
    """The drone side (docs/INTERFACES.md 6, docs/HARNESS.md): the PPS inputs through their 74LVC1G17s, the two
    ZED-F9Ps' Qwiic buses through their TCA4307s (OUT on the cable, IN on the FPGA's side, EN from the cable's 3.3 V,
    READY to the FPGA, 2.2 k up on the FPGA's side), the Cube Orange's TELEM through the 74LVC2G17s, TRIG OUT through
    both halves of a 74LVC2G17 and 68 ohm each, the pMCU's I2C and reset to the FPGA (ALERT_N went on 2026-11-27)."""
    out = {
        "PPS (GPSDO)": [("J402", "1"), ("U402", "2"), ("U402", "4"), fb("PPS_GPSDO")],
        "PPS to the pMCU": [("U402", "4"), ("U407", "37")],
        "F9P A TIMEPULSE": [("J901", "5"), ("U902", "2"), ("U902", "4"), fb("PPS_F9P", r"^R\d+ 22$")],
        "F9P B TIMEPULSE": [("J902", "5"), ("U1508", "2"), ("U1508", "4"), fb("PPS_F9P_B", r"^R\d+ 22$")],
        "TELEM RX in": [("J1502", "2"), ("U1503", "1"), ("U1503", "6"), fb("TELEM_RX")],
        "TELEM CTS in": [("J1502", "5"), ("U1503", "3"), ("U1503", "4"), fb("TELEM_CTS")],
        "TELEM TX out": [fb("TELEM_TX"), ("U1504", "1"), ("U1504", "6"), ("J1502", "3")],
        "TELEM RTS out": [fb("TELEM_RTS"), ("U1504", "3"), ("U1504", "4"), ("J1502", "4")],
        "TRIG OUT, gate 1": [fb("TRIG_OUT"), ("U1417", "1"), ("U1417", "6"), ("J1401", "1", r"^R\d+ 68$")],
        "TRIG OUT, gate 2": [fb("TRIG_OUT"), ("U1417", "3"), ("U1417", "4"), ("J1401", "1", r"^R\d+ 68$")],
        "TRIG_OUT pull-down": [fb("TRIG_OUT"), ("=NET", "GND", r"^R\d+ 10k$")],
        "pMCU I2C SCL": [fb("PMCU_SCL"), ("U407", "45")],
        "pMCU I2C SDA": [fb("PMCU_SDA"), ("U407", "46")],
        "pMCU I2C SCL pull-up": [("U407", "45"), ("=NET", "+3V3", r"^R\d+ 4.7k$")],
        "pMCU I2C SDA pull-up": [("U407", "46"), ("=NET", "+3V3", r"^R\d+ 4.7k$")],
        "PMCU_NRST": [fb("PMCU_NRST"), ("U407", "10"), ("J403", "3")],
        "pMCU SWD": [("J403", "2"), ("U407", "35"), ("U407", "36"), ("J403", "4")],
        # (2026-11-27, item 4 C2) the CC lines into an ADS7128 by the USB-C (0x10 on the pMCU's sensors bus)
        "MON_CC1": [("U1204", "=AIN0"), ("J1201", "A5", r"^R\d+ 10k$")],
        "MON_CC2": [("U1204", "=AIN1"), ("J1201", "B5", r"^R\d+ 10k$")],
        "CC ADC SCL": [("U1204", "=SCL"), ("U407", "25")],
        "CC ADC SDA": [("U1204", "=SDA"), ("U407", "26")],
        "CC1 ESD": [("J1201", "A5"), ("U1205", "3")],          # (2026-11-27) the TPD2E2U06 at the connector
        "CC2 ESD": [("J1201", "B5"), ("U1205", "5")],
        "CC ESD ground": [("U1205", "4"), ("=NET", "GND")],
        "IMU_INT1": [fb("IMU_INT1"), ("U1416", "4")],
        "IMU_INT2": [fb("IMU_INT2"), ("U1416", "9")],
        "BUCK5_PG": [fb("BUCK5_PG"), ("U1303", "=PGOOD")],
        "PWR_ST": [fb("PWR_ST"), ("U1304", "=ST")],
    }
    for ab, J, U, pps in (("A", "J901", "U1506", "U902"), ("B", "J902", "U1507", "U1508")):
        out["F9P %s SDA" % ab] = [(J, "2"), (U, "=SDAOUT"), (U, "=SDAIN"), fb("F9P%s_SDA" % ab)]
        out["F9P %s SCL" % ab] = [(J, "3"), (U, "=SCLOUT"), (U, "=SCLIN"), fb("F9P%s_SCL" % ab)]
        out["F9P %s SDA pull-up" % ab] = [fb("F9P%s_SDA" % ab), ("=NET", "+3V3", r"^R\d+ 2.2k$")]
        out["F9P %s SCL pull-up" % ab] = [fb("F9P%s_SCL" % ab), ("=NET", "+3V3", r"^R\d+ 2.2k$")]
        out["F9P %s enable" % ab] = [(J, "1"), (U, "=EN", r"^R\d+ 10k$")]
        out["F9P %s READY" % ab] = [(U, "=READY"), fb("F9P%s_READY" % ab)]
    # the sensors' bus (docs/INTERFACES.md 4: the pMCU's PB13/PB14, 4.7 k up): every chip of its table on both lines
    sensors = ["U410", "U411", "U1309", "U1310", "U1302", "U1312", "U1420", "U505", "U506", "U507", "U508", "U510", "U511",
               "U512", "U513", "U1407", "U1408", "U1409", "U1410", "U1411", "U1412", "U1413", "U1414", "U1416"]
    # the USB memory's data output pulled up on its own side of the 2.2 k (FT2232H data sheet, table 3.4; 2026-12-25)
    out["USB memory DO pull-up"] = [("U1203", "1"), ("=NET", "+3V3", r"^R\d+ 10k$")]
    out["USB memory DO to EEDATA"] = [("U1203", "1"), ("U1202", "61", r"^R\d+ 2.2k$")]
    out["sensors' I2C SCL"] = [("U407", "25")] + [(u, "=SCL") for u in sensors] + [("U1415", "=SCK"), ("=NET", "+3V3", r"^R\d+ 2.2k$")]
    out["sensors' I2C SDA"] = [("U407", "26")] + [(u, "=SDA") for u in sensors] + [("U1415", "=SDI"), ("=NET", "+3V3", r"^R\d+ 2.2k$")]
    DNP_OK.add("TELEM 5 V sense (optional)")         # gen/sch_io.py: the Cube's 5 V, sensed only if its 10 k / 10 k are fitted
    return out


def storage_paths():
    """The microSD and the eMMC on bank 7 (docs/INTERFACES.md 6): 33 ohm on each CLK, 22 ohm on the rest at the FPGA;
    the microSD's CMD and DAT0-3 47 k up to its switched supply (TPS22918 U1501, SD_PWR_EN 100 k down), its card
    detect; the eMMC's CMD 10 k and DAT0-7 47 k up to +3V3, RST_N 47 k up."""
    out = {}
    sd = [("SD_CLK", "=CLK", "33"), ("SD_CMD", "=CMD", "22"), ("SD_D0", "=DAT0", "22"), ("SD_D1", "=DAT1", "22"),
          ("SD_D2", "=DAT2", "22"), ("SD_D3", "=DAT3/CD", "22")]
    for sig, pin, r in sd:
        out["microSD %s" % sig[3:]] = [fb(sig), ("J1501", pin, r"^R\d+ %s$" % r)]
        if sig != "SD_CLK":
            out["microSD %s pull-up" % sig[3:]] = [("J1501", pin), ("U1501", "=VOUT", r"^R\d+ 47k$")]
    out["microSD card detect"] = [fb("SD_CD_N"), ("J1501", "=DET")]
    out["microSD power"] = [fb("SD_PWR_EN"), ("U1501", "=ON"), ("U1501", "=VOUT"), ("J1501", "=VDD")]
    out["SD_PWR_EN pull-down"] = [fb("SD_PWR_EN"), ("=NET", "GND", r"^R\d+ 100k$")]
    emmc = [("EMMC_CLK", "=CLK", "33", None), ("EMMC_CMD", "=CMD", "22", "10k"), ("EMMC_RST_N", "=RSTN", "22", "47k")] + \
           [("EMMC_D%d" % k, "=DAT%d" % k, "22", "47k") for k in range(8)]
    for sig, pin, r, up in emmc:
        out["eMMC %s" % sig[5:]] = [fb(sig), ("U1505", pin, r"^R\d+ %s$" % r)]
        if up:
            out["eMMC %s pull-up" % sig[5:]] = [("U1505", pin), ("=NET", "+3V3", r"^R\d+ %s$" % up)]
    return out


def bus(pairs):
    """One path for a bus of (FPGA hop, far hop) pairs, ball to pin, pin to pin, pin to ball, ball to ball...: each
    ball-to-pin step is walked, the steps within a part are free."""
    out = []
    for i, (b, p) in enumerate(pairs):
        out += [b, p] if i % 2 == 0 else [p, b]
    return out


def digital_paths():
    """The FPGA's own neighbours (docs/INTERFACES.md 5): the SDRAM, the flash, the PHY's RGMII and management, the
    FT2232H's JTAG, serial and configuration lines, the TC2030 JTAG, the 25 MHz clock.  Each bus is one path, ball to
    pin to pin to ball: the far pins named by their functions."""
    sdram = []
    for sig in sorted(s for s in PLAN["assign"] if s.startswith("SDRAM_")):
        f = sig[6:]
        f = {"A10": "A10/AP", "DQML": "LDQM", "DQMH": "UDQM"}.get(f, f)
        sdram.append((fb(sig), ("U1002", "=" + f)))
    eth = []
    fn = {"TXD0": "TXD0", "TXD1": "TXD1", "TXD2": "TXD2", "TXD3": "TXD3", "TX_CTL": "TXCTL", "TXC": "TXC",
          "RXD0": "RXD0/RXDLY", "RXD1": "RXD1/TXDLY", "RXD2": "RXD2/PLLOFF", "RXD3": "RXD3/PHYAD0",
          "RX_CTL": "RXCTL/PHYAD2", "RXC": "RXC/PHYAD1", "MDC": "MDC", "MDIO": "MDIO", "INT_N": "INTB/PMEB",
          "RST_N": "PHYRSTB"}
    for sig, f in fn.items():
        eth.append((fb("ETH_" + sig), ("U1101", "=" + f)))
    flash = []
    for sig, f in (("FLASH_CS_N", "~{CS}"), ("FLASH_SCK", "CLK"), ("FLASH_IO0", "DI/IO_{0}"), ("FLASH_IO1", "DO/IO_{1}"),
                   ("FLASH_IO2", "~{WP}/IO_{2}"), ("FLASH_IO3", "~{HOLD}/~{RESET}/IO_{3}")):
        flash.append((fb(sig), ("U1003", "=" + f)))
    ft = []
    for sig, f in (("JTAG_TCK", "ADBUS0"), ("JTAG_TDI", "ADBUS1"), ("JTAG_TDO", "ADBUS2"), ("JTAG_TMS", "ADBUS3"),
                   ("PROGRAMN", "ADBUS7"), ("DONE", "ADBUS5"), ("INITN", "ADBUS6"), ("UART_RX", "BDBUS0"),
                   ("UART_TX", "BDBUS1"), ("FTDI_RTS_N", "BDBUS2"), ("FTDI_DTR_N", "BDBUS4")):
        ft.append((fb(sig), ("U1202", "=" + f)))
    tc = []
    for sig, pin in (("JTAG_TMS", "2"), ("JTAG_TDO", "3"), ("JTAG_TCK", "4"), ("JTAG_TDI", "6")):
        tc.append((fb(sig), ("J1202", pin)))
    return {"SDRAM (W9825G6KH U1002)": bus(sdram), "Ethernet RGMII and MDIO (RTL8211FI U1101)": bus(eth),
            "flash (W25Q128JV U1003)": bus(flash), "FT2232H (JTAG, serial, PROGRAMN, DONE, INITN)": bus(ft),
            "TC2030 JTAG (J1202)": bus(tc), "CLK25": [("X1001", "=OUT"), fb("CLK25", r"^R\d+ 33$")]}


def power_paths():
    """The power entries (docs/INTERFACES.md 4, PLAN.md 9): the drone's XT30 through the 5 A fuse, the LM74800's two
    AO4262Es (back to back, the gates from DGATE and HGATE) and the INA226's 10 mohm (0x44) to the bucks; USB-C VBUS
    through its 50 mohm (INA3221 0x42 ch1) to both TPS2121s' IN2; the main mux's output through 20 mohm (U411 ch1) to
    +5V; the heaters' mux through 20 mohm (INA226 0x46) to +5V_HEAT."""
    return {
        "drone input": [("J1301", "2"), ("F1301", "1"), ("F1301", "2"), ("Q1301", "1"), ("Q1301", "5"), ("Q1302", "5"),
                        ("Q1302", "1"), ("U1302", "=IN+"), ("=NET", "+VIN_BUCK", r"^R\d+ 0.01$"), ("U1302", "=IN-"),
                        ("U1303", "20"), ("U1313", "20")],
        "LM74800 DGATE": [("U1301", "=DGATE"), ("Q1301", "4")],
        "LM74800 HGATE": [("U1301", "=HGATE"), ("Q1302", "4")],
        "USB VBUS": [("J1201", "A4"), ("U1309", "=IN+1"), ("=NET", "VBUS_S", r"^R\d+ 0.05$"), ("U1309", "=IN-1"),
                     ("U1304", "=IN2"), ("U1311", "=IN2")],
        "main mux to +5V": [("U1310", "=IN-2"), ("U1304", "=IN1"), ("U1304", "1"), ("U411", "=IN+1"),
                            ("=NET", "+5V", r"^R\d+ 0.02$"), ("U411", "=IN-1")],
        "heaters' mux to +5V_HEAT": [("U1311", "1"), ("U1312", "=IN+"), ("=NET", "+5V_HEAT", r"^R\d+ 0.02$"), ("U1312", "=IN-")],
    }


def heater_paths():
    """The heater loops (the pod's, gen/sch_heat.py): the pMCU's set point through the 74LVC1G08 (with THERM_N) into
    the TLV9064 section's + input, its output to the BSP295's gate (the BCP56's base until 2026-11-27), the source's current back to the pMCU's ADC.
    gen/sch_heat.UNIT puts loop 1 on section C, 2 on A, 3 on B, 4 on D."""
    sec = {"A": ("3", "1"), "B": ("5", "7"), "C": ("10", "8"), "D": ("12", "14")}     # TLV9064: + input, output
    out = {}
    for n, (mcu, gate, unit, adc) in {1: ("28", "U502", "C", "19"), 2: ("29", "U503", "A", "20"), 3: ("32", "U504", "B", "21"),
                                      4: ("33", "U509", "D", "16")}.items():
        out["heater %d" % n] = [("U407", mcu), (gate, "1"), (gate, "4"), ("U501", sec[unit][0]), ("U501", sec[unit][1]),
                                ("Q50%d" % n, "1"), ("Q50%d" % n, "3"), ("U407", adc)]
    return out


def rp13_paths():
    """Netlists rp13 and rp14 (2026-12-01; the strategy reviews' A4, A5, A10 and B8, and the coordinator's item 7): one
    16-bit level converter a lane (U412 at 0x47, U413 at 0x4F; ADS112C04) beside its transmit flip-flop, reading the
    thermistor under the flip-flop against a 200 k thin film on REFP/REFN, a Kelvin tap of +2V5_CML from the
    flip-flop's VCC pin (16.9 k at the pin into 16.9 k and 100 nF at the converter) and the lane's detector through
    1 k with 100 nF AT THE PIN; the two unfitted links round the LTC6957-1; the configuration watchdog U1004 (MAX6369)
    on PROGRAMN; the FPGA's strap on the pMCU's BOOT0."""
    out = {}
    for ch, det, ff, u, th, tap, d in (("A", "U203", "U201", "U412", "TH201", "R295",
                                        dict(rs="R440", cd="C442", rb="R442", cb="C444", rt="R446", rr="R447", cr="C446", cp="C447")),
                                       ("B", "U303", "U301", "U413", "TH301", "R395",
                                        dict(rs="R450", cd="C452", rb="R452", cb="C454", rt="R456", rr="R457", cr="C456", cp="C457"))):
        # the detector's RMS output: to the pMCU's 12-bit ADC as before, and to the converter's AIN3; the capacitor on
        # the PIN's net (a walk from the pin reaches ground through it alone: the resistor's far end is the detector's)
        out["DET_%s to the pMCU" % ch] = [(det, "10"), ("U407", "13" if ch == "A" else "14", r"^R\d+ 1k$")]
        out["DET_%s to its converter" % ch] = [(det, "10"), (u, "4", r"^%s 1k$" % d["rs"]), ("=NET", "GND", r"^%s 100nF$" % d["cd"])]
        # the tap: pad 1 of the 16.9 k on +2V5_CML with the flip-flop's VCC pin, pad 2 to the converter's AIN2
        out["Kelvin tap %s" % ch] = [(ff, "12"), (tap, "1"), (tap, "2"), (u, "5")]
        out["Kelvin tap %s, the divider's lower half at the converter" % ch] = [(u, "5"), (d["rb"], "1"), (d["rb"], "2"), ("=NET", "GND")]
        out["Kelvin tap %s, 100 nF at the converter" % ch] = [(u, "5"), (d["cb"], "1"), (d["cb"], "2"), ("=NET", "GND")]
        # the thermometer: +3V3_RF, 100 k, AIN0, the NTC, AIN1 and REFP, 200 k thin film, REFN on ground
        out["thermometer %s, the chain" % ch] = [(u, "10"), (d["rt"], "1"), (d["rt"], "2"), (u, "9"), (th, "1"), (th, "2"),
                                                 (u, "8"), (d["rr"], "1"), (d["rr"], "2"), (u, "6"), ("=NET", "GND")]
        out["thermometer %s, REFP on the NTC's lower end" % ch] = [(u, "7"), (th, "2"), (d["rr"], "1"), (u, "8")]
        out["thermometer %s, 10 nF across the pair" % ch] = [(u, "9"), (d["cp"], "1"), (d["cp"], "2"), (u, "8")]
        out["thermometer %s, 10 nF across the reference" % ch] = [(u, "7"), (d["cr"], "1"), (d["cr"], "2"), (u, "6")]
        out["converter %s SDA" % ch] = [("U407", "26"), (u, "13")]
        out["converter %s SCL, and A0 on it" % ch] = [("U407", "25"), (u, "14"), (u, "15"), ("U407", "25")]
        out["converter %s RESET on DVDD" % ch] = [(u, "1"), (u, "11"), ("=NET", "+3V3_RF")]
    out["converter A, A1 on DVDD (0x47)"] = [("U412", "16"), ("U412", "11"), ("=NET", "+3V3_RF")]
    out["converter B, A1 on SCL (0x4F)"] = [("U407", "25"), ("U413", "16")]
    out["TMP1075 U513, A1 on SCL (0x5F; it was 0x4F)"] = [("U407", "25"), ("U513", "6")]
    # rp14, item 8: each heater set line held low at its gate while the pMCU is blank, in reset or halted; the pMCU's
    # reset line held high while the FPGA is unconfigured
    for n, gate in ((1, "U502"), (2, "U503"), (3, "U504"), (4, "U509")):
        out["HEAT%d_SET pull-down at its gate" % n] = [(gate, "1"), ("=NET", "GND", r"^R%d 100k$" % (547 + n))]
    out["PMCU_NRST pull-up"] = [("U407", "10"), ("=NET", "+3V3", r"^R460 2.2k$")]
    out["PMCU_NRST 100 nF at the pMCU"] = [("U407", "10"), ("=NET", "GND", r"^C460 100nF$")]
    # the heater arm line: the pMCU's PA1 feeds THERM_N's pull-up (2.2 k) and has 1 k to ground
    out["HEAT_ARM to THERM_N's pull-up"] = [("U407", "12"), ("R536", "1"), ("R536", "2"), ("U502", "2"), ("U505", "3"), ("U407", "23")]
    out["HEAT_ARM pull-down"] = [("U407", "12"), ("=NET", "GND", r"^R552 1k$")]
    # the LTC6957-1's bypass: IN+ to OUT1+ through R180, IN- (its 100 nF to ground) to OUT1- through R181, both DNP
    # (rp17) the links fitted, U101 not
    out["LTC6957-1 bypass, + leg (R180)"] = [("C101", "2"), ("R180", "1"), ("R180", "2"), ("C105", "1")]
    out["LTC6957-1 bypass, - leg (R181)"] = [("C102", "1"), ("R181", "1"), ("R181", "2"), ("C106", "1")]
    out["LTC6957-1 IN- at AC ground"] = [("U101", "4"), ("=NET", "GND", r"^C\d+ 100nF$")]
    # the configuration watchdog
    out["watchdog kick"] = [fb("WDT_KICK"), ("U1004", "1"), ("=NET", "GND", r"^R1026 10k$")]
    out["watchdog onto PROGRAMN"] = [("U1004", "7"), fb("PROGRAMN", r"^R1028 0$")]
    # (rp15) armed by the pMCU: SET2 = DONE AND WDT_EN (U1005), SET0 = NOT SET2 (U1006 gate 1), WDT_EN 10 k down
    out["watchdog arm: DONE into the AND"] = [fb("DONE"), ("U1005", "1")]
    out["watchdog arm: WDT_EN (PA0) into the AND"] = [("U407", "11"), ("U1005", "2")]
    out["watchdog arm: WDT_EN pull-down"] = [("U1005", "2"), ("=NET", "GND", r"^R1027 10k$")]
    out["watchdog SET2 = DONE AND WDT_EN"] = [("U1005", "4"), ("U1004", "6"), ("U1006", "1")]
    out["watchdog SET0 = NOT SET2"] = [("U1006", "6"), ("U1004", "4")]
    out["watchdog SET1 high"] = [("U1004", "5"), ("=NET", "+3V3")]
    out["watchdog arm gates' supplies"] = [("U1005", "5"), ("U1006", "5"), ("=NET", "+3V3")]
    # (rp16) THERM_N low cuts +5V_HEAT at the heaters' mux: HEAT_OFF = NOT THERM_N into OV1, and into OV2 through D1304
    out["heater cut: THERM_N into U1314"] = [("U407", "23"), ("U1314", "1")]
    out["heater cut: HEAT_OFF onto OV1, 100 k down"] = [("U1314", "6"), ("U1311", "5"), ("=NET", "GND", r"^R1351 100k$")]
    out["heater cut: HEAT_OFF through D1304 onto OV2"] = [("U1314", "6"), ("U1311", "4", r"^D1304 1N4148WS$")]
    out["heater cut: OV2's VBUS divider kept"] = [("U1311", "4"), ("=NET", "GND", r"^R1342 10k$")]
    # (rp16) each channel's TX gate's own 100 nF
    for u, c in (("U202", "C298"), ("U302", "C398")):
        out["%s's 100 nF on its VCC pin's net" % u] = [(u, "5"), (c, "1")]
        out["%s's 100 nF to ground" % u] = [(c, "2"), ("=NET", "GND")]
    # the boot strap: the FPGA's ball through 1 k to PA14-BOOT0, which is also the Tag-Connect's SWCLK; 10 k down
    out["PMCU_BOOT0"] = [fb("PMCU_BOOT0"), ("U407", "36", r"^R444 1k$"), ("J403", "4")]
    out["PMCU_BOOT0 pull-down"] = [("U407", "36"), ("=NET", "GND", r"^R445 10k$")]
    # A5: the tap switches on +3V3_RF (their VCC pins and each one's 100 nF)
    for u, c in (("U712", "C737"), ("U812", "C837")):
        out["tap switch %s on +3V3_RF" % u] = [(u, "6"), (c, "1"), ("=NET", "+3V3_RF")]
    return out


PATHS = {}
for _f in (channel_paths, bank_paths, gnss_paths, clock_paths, monitor_paths, io_paths, storage_paths, digital_paths,
           power_paths, heater_paths, rp13_paths):
    PATHS.update(_f())
