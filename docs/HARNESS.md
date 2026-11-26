# The drone harness (shared by both boards; PARITY item P22)

Every cable between the drone and our board is the same for the pod and for the ECP5 board, so one harness serves either.
Each board's build/harness.json lists its connectors by function, and tools/parity_check.py compares them. The table
below is the specification; a board that disagrees with it is the one to change.

| function | connector | pins, from our board's side | the far end |
|---|---|---|---|
| F9P_A, F9P_B | JST-GH 6 (SM06B-GHS-TB) | 1 QWIIC_3V3 sense (never driven by us), 2 SDA, 3 SCL, 4 GND, 5 TIMEPULSE, 6 GND | SparkFun GPS-RTK-SMA (GPS-16481): the Qwiic JST-SH 4 (GND black, 3.3 V red, SDA blue, SCL yellow) plus a wire from its PPS pin. Twist each signal with a ground; 1 m at most; tie the SH plug down (friction lock only) |
| TELEM | JST-GH 6, Pixhawk connector standard | 1 NC (the Cube's 5 V), 2 RX, 3 TX, 4 RTS, 5 CTS, 6 GND (3.3 V UART) | the Cube Orange's TELEM2, a 1:1 cable (its pin 2 is its TX) |
| TRIG_OUT | MMCX | signal, shell GND; 3.3 V into 50 ohm through 33 ohm | a scope or analyser |
| REF_IN | SMA jack, edge (BWSMA-KWE-Z001; the ECP5 board's J101, as the pod's) | 1 the reference (10-200 MHz, -4 to +16 dBm into 50 ohm; DC-blocked behind a 6 dB pad), shell GND | the drone's GPSDO |
| RF_OUT_A, RF_OUT_B | SMA jack, edge (BWSMA-KWE-Z001; the ECP5 board's J201, J301, as the pod's) | 1 the channel's output, shell GND | the transmit antenna's feed |
| GNSS_IN_0, GNSS_IN_1 | **SMA, edge-mount** (BWSMA-KWE-Z001, as REF_IN and RF_OUT). MMCX only if an SMA cannot fit, and then on both boards. Never U.FL (Jason, Prompt 45) | 1 the sampler's L1 input (DC-blocked: no antenna power from us), shell GND | the GNSS antennas' splitter ports |
| power | **differs, allowed:** XT30 on the ECP5 board; the Brain-1's supply for the pod | | the drone's battery or BEC |

**No U.FL on any connector a cable attaches to in the field** (Jason, 2026-11-25: "U.FL cannot be something for in
the field, only for bench debugging and only if there's really absolutely no room for anything else"). Field
connectors are SMA, or MMCX where an SMA cannot fit. U.FL is allowed only for a bench test point with no room for an
MMCX.

The first board to write build/harness.json for REF_IN, RF_OUT and GNSS_IN sets the connector type. The other matches
it, or the coordinator records here why it can't.
