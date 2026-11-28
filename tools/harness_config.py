# The harness connectors of DroneChirp-ECP5 (forked; tools/harness.py is shared): function -> (reference, part,
# {pin: (the net's name must match this, the pin's function from our board's side)}).  docs/HARNESS.md is the
# specification these must match.
NETLIST = "hardware/checks/netlist.net"
_GH6_F9P = lambda ab: {"1": (r"^F9P%s_3V3$" % ab, "QWIIC_3V3_SENSE"), "2": (r"^F9P%s_SDA_J$" % ab, "SDA"),
                       "3": (r"^F9P%s_SCL_J$" % ab, "SCL"), "4": (r"^GND$", "GND"),
                       "5": (r"^(F9P_PPS_IN|F9PB_PPS_J)$", "TIMEPULSE"), "6": (r"^GND$", "GND")}
CONNECTORS = {
    "F9P_A": ("J901", "SM06B-GHS-TB", _GH6_F9P("A")),
    "F9P_B": ("J902", "SM06B-GHS-TB", _GH6_F9P("B")),
    # the Pixhawk standard's TELEM, named from our side (its pin 2 is the Cube's TX: our RX)
    "TELEM": ("J1502", "SM06B-GHS-TB", {"1": (r"^unconnected-\(J1502-Pin_1", "NC"), "2": (r"^TELEM_P2$", "RX"),
                                        "3": (r"^TELEM_P3$", "TX"), "4": (r"^TELEM_P4$", "RTS"),
                                        "5": (r"^TELEM_P5$", "CTS"), "6": (r"^GND$", "GND")}),
    "TRIG_OUT": ("J1401", "BWMMCX-KE", {"1": (r"^TRIG_J$", "TRIG_OUT"), "2": (r"^GND$", "GND")}),
    "REF_IN": ("J101", "BWSMA-KWE-Z001", {"1": (r"^Net-\(D101-A1\)$", "REF_IN"), "2": (r"^GND$", "GND")}),
    "RF_OUT_A": ("J201", "BWSMA-KWE-Z001", {"1": (r"^Net-\(D201-A1\)$", "RF_OUT"), "2": (r"^GND$", "GND")}),
    "RF_OUT_B": ("J301", "BWSMA-KWE-Z001", {"1": (r"^Net-\(D301-A1\)$", "RF_OUT"), "2": (r"^GND$", "GND")}),
    "GNSS_IN_0": ("J701", "BWSMA-KWE-Z001", {"1": (r"^G0_JACK$", "GNSS_IN"), "2": (r"^GND$", "GND")}),
    "GNSS_IN_1": ("J801", "BWSMA-KWE-Z001", {"1": (r"^G1_JACK$", "GNSS_IN"), "2": (r"^GND$", "GND")}),
}
