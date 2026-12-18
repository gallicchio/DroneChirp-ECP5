# DroneChirp-ECP5: hand-off pointer (2026-12-18)

The coordinator's hand-off for both DroneChirp boards is in the pod's repo: ~/pcbs/DroneChirp-TXR/docs/HANDOFF.md
([on GitHub](https://github.com/gallicchio/DroneChirp-TXR/blob/main/docs/HANDOFF.md)). Section 4 there covers this
board.

This board was paused until the pod's RC3 was ready to upload. **It resumed on 2026-12-18:** the pod's RC3 is
installed, and only the owner's order decision remains. rp18 is generated in scratch (the pod's DECISIONS, 2026-12-18),
and the resume's order is in the pod's HANDOFF section 4. Its own routing record and the resume notes are
[docs/HANDOFF_ROUTING.md](HANDOFF_ROUTING.md):
- section 19.9, the state at the pause;
- section 19.c, the coordinator's notes for the resume.

At the resume, netlist rp18 must carry the generator fixes of 2026-12-09:
- REF IN at +6 dBm;
- REF_MON's filter tuned to 125 MHz;
- LOOP_NOTE;
- sim/power_paths.py's ECP5 path.

The resume also decides the 1.2 ohm heater strings and the heater gains on the frozen placement.
