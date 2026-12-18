# DroneChirp-ECP5: hand-off pointer (2026-12-18)

The coordinator's hand-off for both DroneChirp boards is in the pod's repo: ~/pcbs/DroneChirp-TXR/docs/HANDOFF.md
([on GitHub](https://github.com/gallicchio/DroneChirp-TXR/blob/main/docs/HANDOFF.md)). Section 4 there covers this
board.

This board was paused until the pod's RC3 was ready to upload. **It resumed on 2026-12-18:** the pod's RC3 is
installed, and only the owner's order decision remains. rp18 is frozen in build/frozen_hw_rp18 (2026-12-18; the pod's
DECISIONS); hardware/ stays rp17 until a routed rp18 board is installed. The resume's order is in the pod's HANDOFF
section 4. Its own routing record and the resume notes are
[docs/HANDOFF_ROUTING.md](HANDOFF_ROUTING.md):
- section 19.9, the state at the pause;
- section 19.c, the coordinator's notes for the resume.

Netlist rp18 carries the generator fixes of 2026-12-09:
- REF IN at +6 dBm;
- REF_MON's timing constraint at 125 MHz (gateware/dronechirp_ecp5.lpf; the REF_MON parts are unchanged);
- LOOP_NOTE;
- sim/power_paths.py's ECP5 path.

The 1.2 ohm heater strings were decided on 2026-12-18: the 1.5 ohm strings stay (the pod's DECISIONS). The heater
gains on the frozen placement are re-derived separately.
