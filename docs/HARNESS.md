# The drone harness (shared by both boards; PARITY item P22)

Every cable between the drone and our board is the same for the pod and for the ECP5 board, so one harness serves either.
Each board's build/harness.json lists its connectors by function, and tools/parity_check.py compares them. The table
below is the specification; a board that disagrees with it is the one to change.

| function | connector | pins, from our board's side | the far end |
|---|---|---|---|
| F9P_A, F9P_B | JST-GH 6 (SM06B-GHS-TB) | 1 QWIIC_3V3 sense (never driven by us), 2 SDA, 3 SCL, 4 GND, 5 TIMEPULSE, 6 GND | SparkFun GPS-RTK-SMA (GPS-16481): the Qwiic JST-SH 4 (GND black, 3.3 V red, SDA blue, SCL yellow) plus a wire from its PPS pin. Twist each signal with a ground; 1 m at most; tie the SH plug down (friction lock only) |
| TELEM | JST-GH 6, Pixhawk connector standard | 1 NC (the Cube's 5 V), 2 RX, 3 TX, 4 RTS, 5 CTS, 6 GND (3.3 V UART) | the Cube Orange's TELEM2, a 1:1 cable (its pin 2 is its TX) |
| TRIG_OUT | MMCX | signal, shell GND; 3.3 V CMOS through a series resistor (pod 68 ohm, ECP5 34 ohm: the label table below) | a scope or analyser |
| REF_IN | SMA jack, edge (BWSMA-KWE-Z001; the ECP5 board's J101, as the pod's) | 1 the reference (10-200 MHz: square, or sine +6 to +16 dBm, into 50 ohm; a 6 dB pad to ground at the jack, the DC block behind it: no DC), shell GND | the drone's GPSDO, an LBE-1421: OUT2 at 125 MHz (below) |
| RF_OUT_A, RF_OUT_B | SMA jack, edge (BWSMA-KWE-Z001; the ECP5 board's J201, J301, as the pod's) | 1 the channel's output, shell GND | the transmit antenna's feed |
| GNSS_IN_0, GNSS_IN_1 | **SMA, edge-mount** (BWSMA-KWE-Z001, as REF_IN and RF_OUT). MMCX only if an SMA cannot fit, and then on both boards. Never U.FL (Jason, Prompt 45) | 1 the sampler's L1 input (DC-blocked: no antenna power from us), shell GND. **Pod RC3 (netlist revision 10):** `ANT A` (J701, lane 0) and `ANT B` (J801, lane 1) take the antenna itself, GNSS 1160-1615 MHz, and power it (**about 3.2 V DC comes out of these two jacks:** a DC block before any instrument); an on-board splitter feeds the lane and `UBLOX A` / `UBLOX B` (J703, J803) | the GNSS antennas' splitter ports. **Pod RC3:** the antennas directly, and UBLOX A / B to the F9Ps' SMA (A to the F9P on F9P_A, J901; B to F9P_B, J902) |
| power | **differs, allowed:** XT30 on the ECP5 board; the Brain-1's supply for the pod | | the drone's battery or BEC |

**No U.FL on any connector a cable attaches to in the field** (Jason, 2026-11-25: "U.FL cannot be something for in
the field, only for bench debugging and only if there's really absolutely no room for anything else"). Field
connectors are SMA, or MMCX where an SMA cannot fit. U.FL is allowed only for a bench test point with no room for an
MMCX.

The first board to write build/harness.json for REF_IN, RF_OUT and GNSS_IN sets the connector type. The other matches
it, or the coordinator records here why it can't.

## The drone's GPSDO: a Leo Bodnar LBE-1421 set to 125 MHz (2026-12-01)

The drone carries one GPSDO, a Leo Bodnar LBE-1421, for either board. **OUT2 feeds REF IN at 125 MHz** (the owner's
decision of 2026-12-01, after sim/PATH_MODEL.md 11.17.9: the LMX2572's in-band floor 6-11 dB lower than at 10 MHz, and
the reference's harmonics out of GNSS L1). OUT1 gives the 1 PPS for PPS IN. The unit ships set to 10 MHz, so set it
once before it flies.

**What the LBE-1421 gives** (its data sheet, V1.0 of 2025-07-15, and its product page, leobodnar.com, products_id=399):
- OUT1 1 Hz-800 MHz, or 1 PPS (a 100 ms pulse); OUT2 1 Hz-1.4 GHz; 1 µHz resolution; both SMA.
- 3.3 V CMOS square waves from 50 ohm: 1.65 V into 50 ohm, 3.3 V into a high impedance. Below 400 MHz, +11 dBm, or
  +6 dBm in Low Power Mode.
- "All settings are stored inside the device and maintain values when off." USB is needed only to change them.

**What the board needs:** REF IN takes 10-200 MHz, a square wave or a sine of +6 to +16 dBm (the label table below).
At normal power the LBE-1421's square gives about 0.55 V p-p at the LMX2572's OSCinP (computed, 2026-12-24), inside its 0.3-3.6 V
single-ended range, with fast edges. Low Power Mode's +6 dBm leaves 0.36-0.42 V p-p there, close to the 0.3 V minimum.
**So use normal power.** PPS IN takes 0 to +5 V; it is high-impedance (100 k, the 49.9 ohm termination DNP), so OUT1's
PPS arrives at 3.3 V.

**Setting it up**, once, with the LBE-1421 on a computer's USB:
1. Run Leo Bodnar's own configuration tool:
   - Windows: "LBE-1421 Configuration Software" v1.09 (leobodnar.com/files/LBE-1421-Configuration-v1.09.exe);
   - macOS: "GPS Locked Clock Source config" on the App Store (Leo Bodnar Electronics; it handles the LBE-1420, 1421,
     1423 and 1425; PPS and power levels since its version 2.3).
   - Linux: the vendor's page links a community tool, github.com/simontheu/lbe-1420. It sets OUT1 only, not OUT2. The
     community tool github.com/bvernoux/lbe-142x (MIT, Linux and Windows) sets both outputs. It needs access to the
     unit's hidraw device; its README gives a udev rule.
2. Set **OUT2 to 125 000 000 Hz, saved**. bvernoux's `--f2` saves to flash; `--f2t` sets a temporary frequency, not saved.
3. Set **OUT1 to 1 PPS**.
4. Set **both outputs to normal power, not Low Power Mode**, and enable them.
5. Read it back, power-cycle it, and read it again. It must show 125000000 Hz on OUT2, 1 PPS on OUT1, normal power,
   the outputs on, and GPS lock once it has sky.

With bvernoux's tool (the LBE-1421's USB product ID is 0x2444):

```
lbe-142x --pid 0x2444 --f2 125000000        # OUT2: 125 MHz, saved to flash
lbe-142x --pid 0x2444 --pps 1               # OUT1: 1 PPS
lbe-142x --pid 0x2444 --pwr1 0 --pwr2 0     # both outputs at normal power (1 = Low Power Mode)
lbe-142x --pid 0x2444 --status              # OUT2 Frequency: 125000000 Hz, 1PPS on OUT1: Enabled, Power Level: Normal
```

The tool also has `--out` (outputs on or off) and `--pll` (0 PLL, 1 FLL). Its README does not say which `--out` value
means on, so read `--status` (`Output(s) Enabled: Yes`) rather than set it blind. Leave the loop mode at PLL
(`Mode: PLL`).

**On the board:** each pMCU's firmware tries 125 MHz at power-up, then 10 MHz, so either is found by itself. For a lab
reference at 25, 50 or 100 MHz, write REF_HZ (0x0A) or store the reference as `CAL_REF_MHZ` (CAL+0x2A, register 0xAA,
in MHz; CONTROL[15] saves it). A 100 MHz lab reference must be stored: autodetect does not try it, and the ECP5's
125 MHz plan would lock a 100 MHz input at 4.0 GHz, the wrong frequency (the pod's would not lock at all). Put
`CAL_REF_MHZ` back (125, or erased) before flight: a stored 100 MHz plan locks a 125 MHz input at the wrong frequency
too (4.6875 GHz on the pod, 6.25 GHz on the ECP5).

Set this way the drone's LBE-1421 has no 10 MHz output (OUT1 is the PPS). A bench instrument that wants a 10 MHz
reference (a VNA, a spectrum analyser) takes it from another GPSDO or the bench's own standard.

## Connector labels (the label helper, 2026-11-26; Jason, Prompt 56)

Every RF connector carries two short lines. Line 1 says what it is and which way the signal goes; line 2 gives the
limit a user must respect. **R/O** marks a test point: read only, so probe it with a 50 ohm instrument and never drive
it. RC2.1's J702 and J802 (`SAMP 0 TP`, `SAMP 1 TP`) take a DC block or a 1 Mohm probe only, never a bare 50 ohm input
(the test-point list below gives each jack's probe).

- **On the board:** each board's gen/silk.py `LABELS`, laid by its silkscreen step. Each label goes where the board
  can be read with the cover on if there is room, on the jack's own face first, beside the jack.
- **On the cover:** the same two lines, debossed 0.4 mm in Liberation Sans Bold with 2.5 mm capitals (mech/labels.py,
  mech/cover.scad). Each sits beside the connector's notch or port. The jacks along the jack end have theirs on the roof
  behind the jack, or on the floor or a side wall where the roof has no room.

Every limit comes from a part on the jack's own path. The pod's and the ECP5 board's paths are the same part for part
except TRIG OUT and the test points. Every 0402 resistor named below is rated 62.5 mW (JLCPCB's parametric data for its
LCSC code). The ESD part at every SMA is the PESD0402V05, rated 5.0 V continuous (its data sheet, "Continuous Operating
Voltage"), which is +24 dBm of sine into 50 ohm. On the pod's RC3 from netlist revision 10, the four GNSS jacks (ANT
and UBLOX, both lanes) carry the ESD103-B1-02EL instead: 15 V working, 0.09 pF, for up to 5 V of antenna bias.

<!-- the functions are written in words here (RF OUT A, not RF_OUT_A): tools/doc_check.py reads any table row
     naming a function in capitals as the harness specification above -->

| connector (pod / ECP5) | label | what it is, which way | the limit, and its source |
|---|---|---|---|
| RF OUT A, B: J201, J301 (both) | `OUT A -17dBm` / `NO DC,<20dBm` (the ECP5: `-16dBm`) | **OUT**: the channel's 300-1500 MHz output, from the 10 dB pad (a 50 ohm source). In band at the PE43711's 0 dB: pod -16.7 dBm typical (-19.2 minimum); ECP5 -15.8 (-18.3). At 31.75 dB: -48.4 (pod), -47.5 (ECP5). Source: build/budget.json, `chain.out_inband_dbm_dsa0` and `dsamax` | **No DC.** The pad's 95.3 ohm shunt (R212 / R312, ARG02FTC95R3) sits across the jack: about 60 ohm to ground at DC with R211 and R210 behind it. 2.4 V of DC alone puts 62.5 mW in it. The PE43711's RF pins must stay at 0 V DC (pe43711.txt: "RF pins 5 and 14 must be at 0 VDC"). **At most +20 dBm into it.** From a 50 ohm source, the jack-side shunt takes 52 % of the power: 62.5 mW / 0.52 = 119 mW = +20.8 dBm. The PE43711 then sees 10 dB less, against its +23 dBm CW (pe43711.txt, Table 2). |
| REF IN: J101 (both) | pod RC3 `REF IN 10-200MHz` / `SQR, SINE +6..+16dBm` (RC2.1 `REF IN NO DC` / `-4..+16dBm`); ECP5 (rp17) `REF IN 10-200MHz` / `SQR/SINE+4..16dBm` (+6, as DECISIONS asks of both boards, at its next netlist revision: its docs/HANDOFF_ROUTING.md 19.c) | **IN**: the GPSDO's reference, 10-200 MHz, into 50 ohm. **In flight 125 MHz** from the LBE-1421's OUT2, a 3.3 V CMOS square (the section below); 10 MHz stays a lab reference | **Square, or sine +6 to +16 dBm** (2026-12-01, no squarer: the LTC6957-1 is DNP on RC3 and the ECP5, and REF IN reaches the LMX2572's OSCin through bypass links at 0.37 of the jack's voltage (0.42 was written here until 2026-12-24, without R106's divider into R108). OSCin takes 0.3-3.6 V single-ended, so a sine needs about +4 dBm or more; the LBE-1421's square at normal power gives about 0.55 V p-p there; sim/PATH_MODEL.md 11.17.9). The pod's RC3 silk carries this range (gen/silk.py); RC2.1's `-4..+16dBm` was its squarer's. RC2.1, with the squarer fitted: -4 to +16 dBm. The LTC6957-1 wants 0.2-2 Vpp (ltc6957_6957fb.txt, "Input Signal Level Range, Single-Ended"). The 6 dB pad (R101 150, R102 37.4 series, R103 37.4, into its 2 k input) halves the jack's 0.4-4 Vpp. **No DC.** The pad is at the jack, with the DC block (C101, 100 nF) behind it, so the jack is 50 ohm to ground at DC. 3.1 V puts 62.5 mW in R101. **Damage above about +20 dBm.** Each pad resistor takes a third of the power (3 x 62.5 mW: +22.7 dBm). The LTC6957's input steering diodes (10 mA absolute maximum; IN+ self-biased at 1.8-2.3 V on 3.3 V) conduct from about 3 Vpp at the pin, 6 Vpp (+19.5 dBm) at the jack. |
| PPS IN: J402 (both; the GPSDO's PPS, not a harness row above) | `PPS IN CMOS` / `0..+5V MAX` | **IN**: 1 PPS, 3.3 V or 5 V CMOS. 100 k to ground (pod R408 / ECP5 R406), then 1 k (R409 / R407) into a 74LVC1G17 on +3V3 (U402). The 49.9 ohm termination (R407 / R405) is DNP | **0 to +5 V.** The ESD part at the jack takes 5.0 V continuous. The 74LVC1G17's input itself takes -0.5 to +6.5 V (sn74lvc1g17.txt, 5.1). |
| ANT A, B (pod RC3, netlist revision 10): J701, J801 | `ANT A` / `<-45dBm 3V OUT` (B) | **IN, and DC out**: the antenna, GNSS 1160-1615 MHz (L5/E5a, E5b, L2, E6/B3, L-band corrections, L1). Lane 0 = side A (left), lane 1 = side B. An on-board two-section Wilkinson splits it 3.6 dB to the lane's SAW and 3.7 dB at most to UBLOX A / B (sim/gnss_splitter.py) | **Powers the antenna**: about 3.2 V at 30 mA (3.0 V worst, 65 C) from the pod's +3V3 through a TPS2553 limited to 110-150 mA (a shorted antenna sits at the limit; FAULT on TP750 / TP850) and an LM66100 ideal diode (U752 / U852). **The pod carries the whole load whenever it is on**: the receiver's path, a second LM66100 (U751 / U851), is held off by Q750 / Q850 while the pod's feed is up, so no pod current reaches the receiver, powered or not. **A receiver that feeds 5 V overrides this:** its bias passes the body diode of the LM66100 that is held off, and the antenna sees about 4 to 5 V. No antenna for 3 V only on such a side. "The u-blox wins when present" does not hold: a SparkFun F9P's bias (about 3.2 V behind its 33 ohm) never takes the load from the pod. When the pod's feed is down (pod unpowered, its limiter tripped, or +3V3 lost), the receiver's bias reaches the antenna through U751 / U851. Receiver alone: the antenna's voltage is the receiver's own feed, less 5-25 mV (10-48 mA; sim/gnss_bias.py). An external bias tee of up to 5 V back-feeds nothing while the pod is on; with the pod off and a receiver powered on UBLOX, the tee feeds that receiver's bias (about 51 mA through its 33 ohm), as it would through today's external splitter. ESD103-B1-02EL at the jack: 15 V working. Under -45 dBm in band, as GNSS IN below |
| UBLOX A, B (pod RC3, netlist revision 10): J703, J803 | `UBLOX A` / `DC IN 5V MAX` (B) | **OUT, and DC in**: the splitter's second port, GNSS 1160-1615 MHz, to an F9P's antenna SMA (UBLOX A to the F9P on F9P_A, J901). The F9P's own antenna bias comes in here, 5 V at most. At 3.3 V (the F9P boards of the plan) it reaches ANT A / B only while the pod's feed is down, through an LM66100 that is held off otherwise. **At 5 V it reaches ANT A / B always, less a diode's drop: about 4 to 5 V on the antenna,** because the LM66100 that is held off still has its body diode from UBLOX to ANT (its data sheet, Table 1); no pod DC ever appears here (the LM66100's leakage, 2.7 uA at 85 C, into a 10 k bleed: under 0.03 V open) | **Up to 5 V of DC in**, from the receiver only. **Fit a 50 ohm cap on an unused UBLOX jack**: left open, it costs the pod's lane 2.0 dB and 1.4 ns p-p of ripple across L1 (0.3 dB, 0.2 ns with it: build/gnss_ripple.json) |
| GNSS IN 0, 1: J701, J801 (both; on the pod, RC2.1 and RC3 before netlist revision 10) | `GNSS IN 0 L1` / `<-45dBm NO BIAS` | **IN**: GNSS L1 (the SAWs pass 1559-1606 MHz). The splitter's port carries about -72 to -65 dBm of noise in the band (gnss_timing/FRONTEND.md 2.2) | **No bias from us.** The F9P powers the antenna through the splitter's DC port. C701 / C801 (33 pF C0G, 50 V) blocks DC behind the ESD part, so up to 5 V of DC on the jack is safe and more is not. **Under -45 dBm in band.** LNA4's input is 43.4 dB above the jack (FRONTEND.md 2.3's level plan: -72.3 dBm in, -28.9 dBm after LNA3 and SAW3). The BGA524N6's RF input absolute maximum is 0 dBm (bga524n6.txt, Table 2), and LNA3 can deliver it: IP1dB -12 dBm at 2.8 V (Table 5), so about +6.6 dBm out. An in-band signal above about -43 dBm (-47 dBm with each stage at its 20.8 dB maximum gain) therefore takes LNA4 past its absolute maximum. LNA2 follows at about -17 dBm. Out of band, SAW0 (SAFFB1G56AC0F0A: +15 dBm input power; at least 25 dB of rejection anywhere, FRONTEND.md 2.3) keeps LNA1 under its 0 dBm, so the limit there is +15 dBm. |
| TRIG OUT: pod J404 / ECP5 J1401 (MMCX) | pod `TRIG OUT 3V3` / `68R SHORT OK`; ECP5 `TRIG OUT 3V3` / `34R NO DRIVE` | **OUT**: 3.3 V CMOS. Pod: a 74LVC1G17 (U415) on +3V3 through 68 ohm (R456; 33 ohm until 2026-11-26). ECP5: a 74LVC2G17's two outputs (U1417) through 68 ohm each (R1437, R1438), 34 ohm | **Never drive it.** An output takes -0.5 V to VCC + 0.5 V (sn74lvc1g17.txt, 5.1). Pod: a short draws 3.3 V over 68 ohm plus the gate's own 12-29 ohm (VOH 2.3 V at -24 mA), 34-41 mA, inside its 50 mA continuous output current (5.1); 50 ohm gets about 1.4 V. ECP5: a short holds each output under 41 mA. |

The test points (bench only; MMCX, under the cover's capped ports). On the pod, each 1 k pick-off is DC-coupled, so the
instrument sees the line's DC through 1 k. On the ECP5 board, each is AC-coupled. A 1 k pick-off into 50 ohm is -26.4
dB; a 470 ohm one, -20.3 dB.

Pod: which probe is safe at each jack (each tap walked in hardware/checks/netlist.net, 2026-12-01). The ECP5 board's
taps all have a series capacitor, so 50 ohm is safe at each.
- **J702, J802: on RC3 any probe,** since netlist revision 10 put 100 pF (C740, C840) behind the 1 k. **On RC2.1 a DC
  block or a 1 Mohm probe only:** there the 1 k has no series capacitor. It leads to the sampler's D
  input, which the chip's own 50 ohm holds at the 1.88 V bias. A bare 50 ohm input draws 1.6 mA through that 50 ohm
  and pulls D about 80 mV below D-bar: an offset in the sampler.
- J102, J103: 50 ohm is safe for the board. No series capacitor, but each line is a driven LVPECL output at 1-2 V.
  The instrument sees about 5 % of that as DC (0.05-0.1 V): add a DC block if its input allows no DC.
- J202, J302, J203, J303: 50 ohm, directly. No series capacitor, but the line sits at 0 V: the balun's winding
  (FF) and the detector tap's 220 + 49.9 ohm (POST) tie it to ground.
- J104: 50 ohm, directly. It has 100 nF in series.

| board | connector | label | what it watches, and how |
|---|---|---|---|
| pod | J102 | `REF SQ TP` / `1k -26dB R/O` | SQ_P through 1 k (R136): on RC3 (the LTC6957-1 DNP) the reference itself at OSCin, through the bypass link R143; on RC2.1 the squarer's OUT1+ (LVPECL) |
| pod | J103 | `CLK 3G75 TP` / `1k -26dB R/O` | the 3.75 GHz bit clock, ADCLK944 Q0+, 1 k (R137) |
| pod | J104 | `REFCLK TP` / `LVDS+ AC R/O` | LMK1D1204 OUT2+ directly, through 100 nF (C151): an LVDS output, the - leg into 49.9 ohm |
| pod | J202, J302 | `FF A TP` / `1k -26dB R/O` (B) | each flip-flop's output after the balun (BANK_x_IN), 1 k (R138, R139) |
| pod | J203, J303 | `POST A TP` / `1k -26dB R/O` (B) | each filtered channel at the PE43711's input (ATTIN_x), 1 k (R140, R141) |
| pod | J702, J802 | `SAMP 0 TP` / `1k -26dB R/O` (1); RC3 netlist revision 10: `SAMP A TP` (B) | each GNSS sampler's D input (Gx_D, biased at 1.88 V), 1 k (R925, R926), and on RC3 100 pF (C740, C840). **RC2.1: a DC block or a 1 Mohm probe only** |
| ECP5 | J106 | `REFCLK TP` / `470 -20dB R/O` | REFBUF_OUT2_P, 470 ohm (R124) and 100 nF |
| ECP5 | J1402 | `REF TP` / `1k -26dB R/O` | SQ_P through 1 k (R1439) and 100 nF: with the LTC6957-1 DNP (rp17) the reference itself through the bypass link; with it fitted, its OUT1+ |
| ECP5 | J1403 | `CLK TP` / `470 -20dB R/O` | CLK_MON_N, 470 ohm (R1440) and 100 pF |
| ECP5 | J1404, J1405 | `FF A TP` / `1k -26dB R/O` (B) | each flip-flop's Q (FFQ_x), 1 k (R1441, R1442) and 100 nF |
| ECP5 | J1406, J1407 | `OUT A TP` / `1k -26dB R/O` (B) | each channel after its filters (POSTF_x), 1 k (R1443, R1444) and 100 nF |
| ECP5 | J702, J802 | `GNSS0 TP` / `1k -26dB R/O` (1) | each GNSS sampler's D input (Gx_D), 1 k (R719, R819) and 33 pF |
| ECP5 | J1003, J1004 | `TX2 P TP` / `CML AC R/O` (N) | the ECP5's spare SerDes lane (DCU1 ch0 TX), directly through 100 nF (C1002, C1003): an output |

## Mounting: how each board is held on the airframe (Thermal agent T2 and its bending-mode helper, 2026-12-01; review B7)

The board's first bending mode with the cover on must be 100 Hz or more (DECISIONS B7: a multirotor's motor band is
about 50-200 Hz). `mech/modes.py` gives it with the cover as built (`mech/modes.txt`, mech/README.md "Bending modes
(B7)") only when the board is held as below. The bring-up tap test (the pod's docs/BRINGUP.md phase 7) checks it.

**The pod (DroneChirp-TXR): 131-175 Hz as built on RC3** (80 x 161.5 mm with RC3's cover; the pod repo's
docs/images/rc3/mech/modes_rc3.txt, 2026-12-09; RC2.1 137-182 Hz).
- **The cold end:** J1 mated to the Brain-1, and an M3 x 12 through each cold-end lug (H1, H2) into the Brain-1's
  standoffs.
  **No metal washer on the board there, and no head or standoff over 6.4 mm:** the ground pad ends at 6.4 mm, and a 7 mm M3 washer
  would lie on the 5 V behind the fuse and on six signals, with only solder mask between (`tools/under_metal.py`, 2026-12-24).
- **The far end: fix the far-end lugs to the airframe with a stiffness of at least 100 kN/m per hole,** normal to the
  board: an M2 x 10 through each far lug (H3, H4) into a standoff on the airframe.
- **What meets it** (k = E A / L for a standoff, 3 E I / L^3 for a bracket arm; hand figures):
  - an aluminium or brass hex standoff, M2 or M2.5, up to 20 mm long (tens of MN/m), or a nylon one up to 15 mm (about
    3 MN/m): the standoff is never the soft part;
  - on an airframe plate or bracket that is itself stiff: aluminium sheet 3 mm thick with the standoff within 30 mm of
    the bracket's fold or fixing (about 350 kN/m for a 20 mm wide arm), or carbon plate 3 mm thick within 30 mm or 2 mm
    within 20 mm (about 250 kN/m).
- **What does not:** a 1.5 mm aluminium arm 30 mm long (about 45 kN/m), rubber or silicone vibration isolators
  (typically 10-50 kN/m), foam tape, or zip ties alone.
- **Without it** (RC2.1's model; RC3's is a few hertz lower): at 50 kN/m a hole the first mode falls to 123 Hz, at
  20 kN/m to 101 Hz; if the far lugs do not tie the cover to fixed screws, 60-105 Hz (RC3 54-92 Hz); with the far end
  free, a 15 Hz cantilever. No far-end bracket is drawn yet.

**DroneChirp-ECP5: 153-197 Hz as built.** The board and its cover are screwed to six standoffs (M3 x 20 through the
cover and the board). The model holds the board's six holes rigid, so the same rule applies to each of the six: a
metal or nylon standoff to a frame plate as above, at least 100 kN/m per hole. Its two props press the board against
the cover; without them its worst case is the bare board's 103 Hz.
