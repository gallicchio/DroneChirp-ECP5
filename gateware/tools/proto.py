"""The DroneChirp-ECP5 UDP command protocol: the one definition the firmware (firmware/proto.h, generated from this
file by `python3 tools/proto.py`) and the host tool (tools/dctx_ecp5.py) share.

Transport: UDP to the firmware's IP, port 7000 (the flash config's udp_port).  Every request gets exactly one reply,
except CAP_READ and EYESCAN results, which come back as several packets.  All fields little-endian.

    request   u8 magic 0xDC | u8 version | u8 cmd | u8 flags | u32 seq | payload
    reply     u8 magic 0xDC | u8 version | u8 cmd | 0x80 | u8 flags | u32 seq | u8 status | 3 x u8 0 | payload

`seq` is echoed.  status 0 = OK; the others are in STATUS below.  A request that is not understood is answered with
BAD_CMD; a reply that never comes means the packet was lost: the host repeats it with the same seq, and the
firmware answers a repeated seq from its reply cache without acting again (so a lost reply never doubles a write).
"""
import struct

MAGIC = 0xDC
VERSION = 1
PORT = 7000
HDR = "<BBBBI"             # magic, version, cmd, flags, seq
RHDR = "<BBBBIB3x"         # magic, version, cmd|0x80, flags, seq, status
MAX_PAYLOAD = 1400

STATUS = {0: "OK", 1: "BAD_CMD", 2: "BAD_ARG", 3: "BUSY", 4: "TIMEOUT", 5: "I2C_NAK", 6: "FLASH_ERROR",
          7: "VERIFY_ERROR", 8: "NOT_READY", 9: "TOO_LONG", 10: "CRC_ERROR",
          11: "NACK"}            # the pMCU's ROM bootloader answered NACK (0x1F) to a frame (firmware/recover.c)

# The clock meters, in the firmware's order (firmware/hw.h CLK_*): STATUS has two fields for each, CLOCKS a row.
CLOCK_NAMES = ["clk25", "dp", "p2c", "ref_mon", "rx0", "rx1", "mon_rx", "eth_rx"]
CLOCK_ROW = "<BBHIIIIIIi"      # built, present, scale, nominal Hz, gate, pps, pps_total, Hz (CLK25), Hz (PPS), ppb (PPS)
CLOCK_ROW_FIELDS = ["built", "present", "scale", "nominal_hz", "gate", "pps", "pps_total", "hz", "hz_pps", "ppb_pps"]
TRIG_SOURCES = {"level": 0, "start": 1, "pps": 2, "eyescan": 3, "wrap0": 4, "wrap1": 5, "monitor": 6, "pps_f9p": 7}
MON_SOURCES = {"mon": 0, "rx0": 1, "rx1": 2, "tx0": 3, "tx1": 4}
MON_SAMPLE = "<qq"             # MON_READ: acc_i, acc_q a sample

# The pMCU's power block (docs/INTERFACES.md 3.1, 0x4100): eight 16-bit words, then RAILX_MV[7] and RAILX_MA[7]
POWER_U16 = ["power_source", "usb_cc", "heater_cap_mw", "source_cap_mw", "cc1_mv", "cc2_mv", "rail_bad", "faults2"]
POWER_RAILS = ["vin", "vbus", "v1v2", "v1v2_vcca", "v2v5", "v5_buck", "v3v3_dly"]
POWER_SOURCES = {0: "not known yet", 1: "USB-C only", 2: "the drone"}

# name: (code, request fields, reply fields).  Fields are (name, struct code); "x" pads; a trailing "*" field is a
# variable-length byte string to the end of the packet.
COMMANDS = {
    "INFO":        (0x01, [], [("id", "I"), ("fw_version", "H"), ("proto_version", "H"), ("linerate_mbps", "I"),
                                ("refclk_khz", "I"), ("pattern_depth", "I"), ("capture_fifo", "I"),
                                ("sys_clk_hz", "I"), ("uptime_s", "I"), ("ip", "I"), ("eb_ip", "I"),
                                ("mac", "6s"), ("eb_mac", "6s"), ("udp_port", "H"), ("pmcu_addr", "B"),
                                ("device_25f", "B"), ("net_dhcp", "B"), ("ident", "*")]),   # ip: the one in use
    "STATUS":      (0x02, [], [("dcu_status", "I"), ("dcu_resets", "I"), ("pod_status", "I"), ("pod_control", "I"),
                                ("delay_value", "H"), ("delay_applied", "H"), ("delay_busy", "B"), ("pad", "3x"),
                                ("freq_dp", "I"), ("freq_refclk", "I"), ("freq_eth_rx", "I"),
                                ("count", "Q"), ("start_state", "I"), ("start_count", "Q"), ("n_starts", "I"),
                                ("lane0_pos", "I"), ("lane0_lag", "I"), ("lane0_bits", "Q"), ("lane0_errors", "Q"),
                                ("lane0_errwords", "I"), ("lane0_events", "I"),
                                ("lane1_pos", "I"), ("lane1_lag", "I"), ("lane1_bits", "Q"), ("lane1_errors", "Q"),
                                ("lane1_errwords", "I"), ("lane1_events", "I"),
                                ("lane0_k", "I"), ("lane0_r", "I"), ("lane0_p0", "I"), ("lane0_source", "I"),
                                ("lane1_k", "I"), ("lane1_r", "I"), ("lane1_p0", "I"), ("lane1_source", "I"),
                                ("cap_status", "I"), ("cap_start_count", "Q"), ("cap_dma0", "I"), ("cap_dma1", "I"),
                                # the clocks: [7:0] present, [15:8] built (CLOCK_NAMES order), [17:16] PPS present;
                                # each clock in Hz against CLK25 (the 1 s gate) and against the selected PPS
                                ("clk_present", "I"), ("ref_mon_ppb", "i"), ("clk25_ppb", "i"),
                                *[(f"{c}_{k}", "I") for c in CLOCK_NAMES for k in ("hz", "hz_pps")],
                                ("mon_status", "I"), ("dcu1_status", "I"),
                                # the board's inputs: [0] BUCK5_PG [1] IMU_INT1 [2] IMU_INT2, [8]/[9] built; the IMU
                                # interrupts' edge counts and the dp count at the last of each
                                ("board_levels", "I"), ("imu0_count", "I"), ("imu0_stamp", "Q"),
                                ("imu1_count", "I"), ("imu1_stamp", "Q"),
                                # the pMCU's power block (0x4100, polled once a second), its age and STATUS
                                ("power_age_ms", "I"), ("pmcu_status", "H"), *[(n, "H") for n in POWER_U16],
                                *[(f"{r}_mv", "h") for r in POWER_RAILS], *[(f"{r}_ma", "h") for r in POWER_RAILS]]),
    "REG_READ":    (0x03, [("addr", "I"), ("n", "I")], [("words", "*")]),
    "REG_WRITE":   (0x04, [("addr", "I"), ("value", "I")], []),
    # Patterns: BEGIN, DATA chunks (bit i of the pattern at byte i // 8, bit i % 8), COMMIT loads the lane's RAM and
    # reads it back.  flags bit 0 of BEGIN: also save to flash slot `slot`.  p0: the start phase for the next START.
    "PAT_BEGIN":   (0x10, [("lane", "B"), ("save", "B"), ("slot", "H"), ("nbits", "I"), ("p0", "I")], []),
    "PAT_DATA":    (0x11, [("lane", "B"), ("pad", "3x"), ("offset", "I"), ("data", "*")], []),
    "PAT_COMMIT":  (0x12, [("lane", "B"), ("pad", "3x"), ("crc32", "I")],
                          [("k", "I"), ("r", "I"), ("words", "I"), ("verify_errors", "I"), ("nbits", "I")]),
    "PAT_FLASH":   (0x13, [("lane", "B"), ("pad", "B"), ("slot", "H"), ("p0", "I")],
                          [("k", "I"), ("r", "I"), ("words", "I"), ("verify_errors", "I"), ("nbits", "I")]),
    "PAT_SLOTS":   (0x14, [], [("slots", "*")]),          # n x (u16 slot, u16 pad, u32 nbits, u32 crc32)
    "LANE":        (0x15, [("lane", "B"), ("source", "B"), ("prbs", "B"), ("txpol", "B"), ("rxpol", "B"),
                           ("pad", "3x"), ("fixed", "Q")], []),
    "PHASE":       (0x16, [("lane", "B"), ("pad", "3x"), ("p0", "I")], []),
    "START":       (0x20, [("mode", "B"), ("pad", "7x"), ("target", "Q")], [("count", "Q")]),
    "STOP":        (0x21, [], []),
    "TXEN":        (0x22, [("on", "B"), ("force", "B"), ("pod", "B"), ("pad", "B")], [("pod_status", "I")]),
    "POD_READ":    (0x30, [("sub", "H"), ("n", "B"), ("pad", "B")], [("data", "*")]),
    "POD_WRITE":   (0x31, [("sub", "H"), ("n", "B"), ("pad", "B"), ("data", "*")], []),
    # PMCU_NRST: a pulse; the firmware holds the delay chip off until the pMCU's PLL relocks (REFCLK stops ~0.3 s).
    # BUSY, and no pulse, while the pMCU's BOOT_OPT says WAITING (its option bytes are about to be written).
    "PMCU_RESET":  (0x33, [], [("relock_ms", "I")]),
    # CONTROL[10]: ALERT_LATCH takes STATUS[13] (heaters limited by the USB-C source; it was "ALERT_N on STATUS[13]"
    # until the pin went, 2026-11-27); save=1 also stores it in the config.
    "ALERT_USB":   (0x34, [("on", "B"), ("save", "B"), ("pad", "2x")], [("control", "H"), ("pad", "2x")]),
    # The pMCU's alerts, polled at 10 Hz over I2C (ALERT_N's place since 2026-11-27, firmware/pmcu.c): its STATUS and
    # ALERT_LATCH at the last poll, the latch bits collected since the last clear (STATUS positions; the firmware
    # clears each one it reads, the latch's write-1-to-clear), and how many alerts began (an empty latch, then not).
    # flags: [0] the last poll found the latch non-empty (ALERT_N would be low), [1] an alert since the last clear,
    # [2] the last poll was answered.  clear=1: the collected bits and [1] cleared (after the reply's values).
    "ALERT":       (0x35, [("clear", "B"), ("pad", "3x")],
                          [("pmcu_status", "H"), ("latch", "H"), ("bits", "H"), ("count", "H"), ("flags", "B"),
                           ("pad", "3x"), ("age_ms", "I")]),
    # The pMCU's ROM bootloader (firmware/recover.c; ST AN4221 over I2C at 0x51, AN2606 for the G0; docs/RECOVERY.md).
    # action: 0 probe (no reset: who answers, BOOT_OPT); 1 enter (method 0 auto: already there, else BOOT_KEY if the
    # firmware answers, else the pin: PMCU_BOOT0 high through a PMCU_NRST pulse; 1 BOOT_KEY only; 2 the pin only);
    # 2 exit (method 0: a PMCU_NRST pulse with BOOT0 low, then Go 0x08000000 if the bootloader is still there; 1 Go
    # only); 3 read memory (addr, n <= 256: data); 4 write memory (addr, data <= 256 bytes, both multiples of 8);
    # 5 erase pages (addr = the first page, n pages; never page 63, the pMCU's CAL page); 6 flash an image (source
    # 0 the staged image (PMCU_IMAGE), 1 the flash's "pmcu" region, 2 its "golden_pmcu" copy): enter, erase the pages
    # it covers, write, read back, exit.  flags: [0] skip the read-back, [1] stay in the bootloader, [2] skip the
    # image's vector-table check.  Every reset is refused (BUSY) while the pMCU's BOOT_OPT says WAITING.
    # state: [0] the bootloader answers, [1] the firmware answers (0x31), [2] BOOT_OPT was read.  method: the one used
    # (RECOVER_METHODS; for flash, [3:0] the way in and [7:4] the way out).
    "RECOVER":     (0x36, [("action", "B"), ("method", "B"), ("source", "B"), ("flags", "B"), ("addr", "I"),
                           ("n", "I"), ("data", "*")],
                          [("state", "B"), ("method", "B"), ("bl_version", "B"), ("ncmds", "B"), ("pid", "H"),
                           ("boot_opt", "H"), ("bytes", "I"), ("pages", "H"), ("errors", "H"), ("app_version", "H"),
                           ("pad", "2x"), ("data", "*")]),
    # A pMCU image staged in the SDRAM for RECOVER (raw binary from 0x08000000, at most 126 kB: the last 2 kB page is
    # the pMCU's CAL block and is never written).  action: 0 info; 1 begin (size); 2 data (offset, data); 3 commit
    # (crc32 of the whole image; save=1 also writes it to the flash's "pmcu" region).  The reply describes the staged
    # image and the two flash copies (size 0 where none is valid).
    "PMCU_IMAGE":  (0x37, [("action", "B"), ("save", "B"), ("pad", "2x"), ("offset", "I"), ("size", "I"),
                           ("crc32", "I"), ("data", "*")],
                          [("staged_size", "I"), ("staged_crc", "I"), ("flash_size", "I"), ("flash_crc", "I"),
                           ("golden_size", "I"), ("golden_crc", "I")]),
    # WDT_KICK and the pMCU's WDT_EN (docs/INTERFACES.md 7).  action: 0 read; 1 arm (pMCU CONTROL[13] = 1, now);
    # 2 disarm (CONTROL[13] = 0, now); 3 stop the kicks until the FPGA's next reset (bring-up's watchdog test: with the
    # watchdog armed, the FPGA reloads 10-30 s later).  save=1 with 1 or 2 also stores the pMCU's CAL_WDT_ARM (0001h
    # or 0000h) and saves its CAL block (CONTROL[15]), so the state holds at every power-up.  kicker: cores/wdt.py's
    # status word; boot_opt [13] is WDT_EN as the pMCU drives it; answered: the pMCU answered.
    "WDT":         (0x38, [("action", "B"), ("save", "B"), ("pad", "2x")],
                          [("kicker", "I"), ("pmcu_control", "H"), ("boot_opt", "H"), ("cal_wdt_arm", "H"),
                           ("answered", "B"), ("pad", "x")]),
    # The SPI flash: its map (soc.py FLASH) and the golden region's block protection (firmware/safety.c), as found at
    # boot and set then.  action: 0 read (the registers read again now); 1 set the protection again.  prot_state:
    # FLASH_PROT_STATES; problems: FLASH_PROBLEMS bits.
    "FLASH":       (0x39, [("action", "B"), ("pad", "3x")],
                          [("bitstream", "I"), ("firmware", "I"), ("pmcu", "I"), ("config", "I"), ("patterns", "I"),
                           ("golden", "I"), ("golden_firmware", "I"), ("golden_pmcu", "I"), ("jump", "I"),
                           ("slots", "H"), ("pad", "2x"), ("sr1", "B"), ("sr2", "B"), ("sr3", "B"),
                           ("prot_state", "B"), ("problems", "B"), ("boot_state", "B"), ("pad2", "2x"),
                           ("sr_writes", "I")]),
    "BAND":        (0x32, [("mask", "B"), ("code", "B"), ("pad", "2x")], [("band", "H"), ("driven", "H")]),
    # enable: 0 the chip not driven (its TCA6416A U107's ports all inputs, pulled low); 1 drive them if the pMCU
    # reports its PLL locked (the board's rule); 2 drive them regardless (the bench); 3 leave as is.  The firmware
    # enables them itself at power-up once the PLL locks.  applied: the word on the expander's pins (0 while not
    # driven; 0xFFFF if it did not answer).
    "DELAY":       (0x40, [("value", "H"), ("setmin", "B"), ("setmax", "B"), ("enable", "B"), ("pad", "3x")],
                          [("applied", "H"), ("enabled", "B"), ("pad", "B")]),
    # The eye scan: steps of the MC100EP196B word from start to stop; per step: settle, re-search both lag
    # checkers, count for dwell_us.  apply: set the centre of the widest window clean on every selected lane.
    "EYESCAN":     (0x41, [("start", "H"), ("stop", "H"), ("step", "H"), ("lanes", "B"), ("apply", "B"),
                           ("settle_us", "I"), ("dwell_us", "I"), ("prbs", "B"), ("pad", "3x")],
                          [("best", "H"), ("lo", "H"), ("hi", "H"), ("n", "H"), ("found", "B"), ("pad", "3x"),
                           ("steps", "*")]),        # n x (u16 value, u8 locked mask, u8 inv mask, u32 err0, u32 err1,
                                                     #      u16 lag0, u16 lag1, u32 bits)
    "LOOPBACK":    (0x42, [("lanes", "B"), ("action", "B"), ("pad", "2x")],
                          [("lane0_lag", "I"), ("lane0_bits", "Q"), ("lane0_errors", "Q"), ("lane0_events", "I"),
                           ("lane1_lag", "I"), ("lane1_bits", "Q"), ("lane1_errors", "Q"), ("lane1_events", "I")]),
    "PPS":         (0x43, [("clear", "B"), ("falling", "B"), ("pad", "2x")],
                          [("count", "Q"),
                           ("g_edge", "Q"), ("g_interval", "Q"), ("g_n", "I"), ("g_level", "I"), ("g_det", "Q"),
                           ("g_pos0", "I"), ("g_pos1", "I"),
                           ("f_edge", "Q"), ("f_interval", "Q"), ("f_n", "I"), ("f_level", "I"), ("f_det", "Q"),
                           ("f_pos0", "I"), ("f_pos1", "I")]),
    # The clock meters (cores/clkmon.py): pps_sel 0 GPSDO / 1 F9P gates the "pps" counts (action 1 sets it).
    "CLOCKS":      (0x44, [("action", "B"), ("pps_sel", "B"), ("pad", "2x")],
                          [("pps_present", "I"), ("pps_sys0", "I"), ("pps_sys1", "I"), ("seq", "I"), ("pps_sel", "I"),
                           ("rows", "*")]),       # len(CLOCK_NAMES) x CLOCK_ROW
    # TRIG OUT (cores/trigout.py): source (TRIG_SOURCES), invert, level (source 0), width in 8 ns cycles.
    "TRIG":        (0x45, [("source", "B"), ("invert", "B"), ("level", "B"), ("pad", "B"), ("width", "H"),
                           ("pad2", "2x")], [("control", "I"), ("built", "B"), ("pad", "3x")]),
    "RXSEL":       (0x50, [("rx_sel", "B"), ("gnss_en", "B"), ("pad", "2x")], []),
    # source: [0] 1 = the DDC's 4-bit I/Q (else raw samples); [1] 1 = lane 1 takes the monitor sampler (DCU1 ch0 RX):
    # the in-flight monitor's snapshots (trigger 3 with a target on a pattern period start aligns them)
    "CAP_START":   (0x51, [("lanes", "B"), ("decim", "B"), ("trigger", "B"), ("source", "B"), ("words", "I"),
                           ("target", "Q")], [("bytes_per_lane", "I")]),
    "CAP_STATUS":  (0x52, [], [("state", "I"), ("start_count", "Q"), ("dma0", "I"), ("dma1", "I"),
                               ("words", "I"), ("decim", "I")]),
    "CAP_READ":    (0x53, [("lane", "B"), ("pad", "3x"), ("offset", "I"), ("length", "I")],
                          [("lane", "B"), ("last", "B"), ("pad", "2x"), ("offset", "I"), ("data", "*")]),
    # The GNSS DDCs (cores/ddc.py): enable mask, output shift, each lane's NCO step 2^32 frac(40 f_c / fs).
    "DDC":         (0x54, [("enable", "B"), ("shift", "B"), ("pad", "2x"), ("dtheta0", "I"), ("dtheta1", "I")],
                          [("present", "B"), ("pad", "3x")]),
    # The in-flight monitor (cores/monitor.py, tools/monlib.py): the 80 I then 80 Q window coefficients (int8) for
    # f_c, the NCO step, P words a period (P a multiple of 10), M periods; starts at the next period of `lane`.
    "MON_START":   (0x55, [("source", "B"), ("invert", "B"), ("lane", "B"), ("shift", "B"), ("mon_sel", "B"),
                           ("pad", "3x"), ("period_words", "I"), ("periods", "I"), ("dtheta", "I"), ("coeffs", "*")],
                          [("samples", "I")]),
    "MON_STATUS":  (0x56, [], [("state", "I"), ("dcu1_status", "I"), ("built", "B"), ("pad", "3x"),
                               ("period_words", "I"), ("periods", "I"), ("dtheta", "I")]),
    "MON_READ":    (0x57, [("offset", "H"), ("count", "H")],
                          [("offset", "H"), ("count", "H"), ("data", "*")]),     # count x MON_SAMPLE
    "CFG_GET":     (0x60, [], [("cfg", "*")]),
    "CFG_SET":     (0x61, [("cfg", "*")], []),
    "CFG_SAVE":    (0x62, [], []),
    "DCU":         (0x70, [("action", "B"), ("sel", "B"), ("adr", "B"), ("data", "B")], [("value", "I")]),
    # DCU1 ch0 TX, the test port: 0 zeros, 1 lane 0's words, 2 lane 1's; idle 1 = electrical idle.
    # The monitor's RF switch: 0 channel A's post-filter tap, 1 channel B's.  U107's P16 since 2026-11-27 (the PE42540's
    # V1: low A, high B); applied: P16 as the expander reads it back (0xFF if it did not answer).
    "MON_SEL":     (0x58, [("sel", "B"), ("pad", "3x")], [("sel", "B"), ("dcu1", "B"), ("applied", "B"), ("pad", "x")]),
    "DCU1_TX":     (0x71, [("source", "B"), ("idle", "B"), ("pad", "2x")], [("dcu1_status", "I")]),
    # The block RAMs read on the DCU's clock against what they should hold (README section 20): the DDC's NCO tables, which
    # come with the bitstream, and each lane's pattern, against the copy it was loaded from.  repair: write what is wrong
    # again.  flags: [0] the build has the tables, [1] [2] lane 0's, 1's pattern is loaded and was compared, [3] the
    # memories are open, [4] the TX PLL lost lock while they were being read (dcu_status mem_suspect; repair clears it).
    # *_bad: wrong entries found; left: still wrong after a repair; first: the first wrong table entry (0xFFFF: none).
    "MEMCHECK":    (0x72, [("repair", "B"), ("pad", "3x")],
                    [("flags", "B"), ("pad", "x"), ("table_bad", "H"), ("pat0_bad", "H"), ("pat1_bad", "H"),
                     ("left", "H"), ("first", "H")]),
    "REBOOT":      (0x7F, [], []),
}
DCU_ACTIONS = {"restart": 0, "rx_restart": 1, "sci_read": 2, "sci_write": 3}
RECOVER_ACTIONS = {"probe": 0, "enter": 1, "exit": 2, "read": 3, "write": 4, "erase": 5, "flash": 6}
RECOVER_ENTER = {"auto": 0, "key": 1, "pin": 2}
RECOVER_EXIT = {"reset": 0, "go": 1}
RECOVER_METHODS = {0: "already in the bootloader", 1: "BOOT_KEY (the pMCU's firmware jumped to its ROM)",
                   2: "the pin (PMCU_BOOT0 high through a PMCU_NRST pulse)", 3: "a PMCU_NRST pulse", 4: "Go 0x08000000",
                   5: "a PMCU_NRST pulse, then Go 0x08000000"}
RECOVER_SOURCES = {"staged": 0, "flash": 1, "golden": 2}
PMCU_IMAGE_ACTIONS = {"info": 0, "begin": 1, "data": 2, "commit": 3}
PMCU_IMAGE_MAX = 0x1F800          # 126 kB: the G071CB's 128 kB less its CAL page (0x0801F800)
WDT_ACTIONS = {"read": 0, "arm": 1, "disarm": 2, "stop": 3}
FLASH_PROT_STATES = {0: "not read", 1: "already set (left alone)", 2: "written and verified", 3: "written, did not take",
                     4: "locked (SRL: the status register is locked until power-off)", 5: "no flash answered",
                     6: "not as wanted (not written: read only)"}
FLASH_PROBLEMS = {0: "CMP set (the protection inverted)", 1: "WPS set (individual block locks, not BP)",
                  2: "QE clear (no quad reads)", 3: "SRL set (locked until power-off)", 4: "a read failed"}
START_MODES = {"now": 0, "pps": 1, "f9p": 2, "count": 3}
SOURCES = {"pattern": 0, "prbs": 1, "fixed": 2, "zeros": 3}
PRBS = {7: 1, 15: 2, 31: 3}
DECIMS = [1, 2, 4, 5, 8, 10, 20, 40]
LOOPBACK_ACTIONS = {"read": 0, "clear": 1, "relock": 2}
EYESCAN_STEP = "<HBBIIHHI"

# The flash config record (firmware/config.c): magic, version, then the fields, then a CRC32 of all before it.
CONFIG = [("magic", "I"), ("version", "H"), ("udp_port", "H"),
          ("ip", "I"), ("netmask", "I"), ("gateway", "I"), ("eb_ip", "I"),
          ("mac", "6s"), ("eb_mac", "6s"),
          # P23: boot_eyescan and boot_txen must be 0 and boot_start_mode 0xFF (CFG_SET refuses anything else):
          # nothing transmits at power-up
          ("pmcu_addr", "B"), ("boot_eyescan", "B"), ("boot_start_mode", "B"), ("boot_txen", "B"),
          ("boot_slot0", "H"), ("boot_slot1", "H"), ("boot_p0_0", "I"), ("boot_p0_1", "I"),
          ("delay_default", "H"), ("es_start", "H"), ("es_stop", "H"), ("es_step", "H"),
          ("es_settle_us", "I"), ("es_dwell_us", "I"),
          ("alert_usb_limit", "B"),                        # 1: keep the pMCU's CONTROL[10] (ALERT_N on a USB limit)
          ("dhcp", "B"), ("pad1", "2x"),                   # P24: 1 = DHCP first, then `ip` (192.168.10.50) after ~10 s
          ("crc32", "I")]
CONFIG_MAGIC = 0x4643_4344        # "DCCF"
NO_SLOT = 0xFFFF


def fmt(fields):
    s = "<"
    for _, c in fields:
        if c != "*":
            s += c
    return s


def pack(name, seq, **kw):
    code, req, _ = COMMANDS[name]
    head = struct.pack(HDR, MAGIC, VERSION, code, 0, seq)
    vals = [kw.get(n, 0) for n, c in req if c not in ("*",) and not c.endswith("x")]
    body = struct.pack(fmt(req), *vals) if req else b""
    tail = [kw.get(n, b"") for n, c in req if c == "*"]
    return head + body + (tail[0] if tail else b"")


def unpack_reply(name, data):
    """The reply as a dict; "status" is the protocol's (no command's reply may have a field of that name)."""
    code, _, rep = COMMANDS[name]
    magic, ver, cmd, flags, seq, status = struct.unpack_from(RHDR, data)
    if magic != MAGIC or cmd != (code | 0x80):
        raise ValueError(f"not a {name} reply: magic {magic:#x} cmd {cmd:#x}")
    off = struct.calcsize(RHDR)
    out = {"seq": seq, "status": status, "status_name": STATUS.get(status, str(status))}
    if status != 0:
        return out
    f = fmt(rep)
    vals = list(struct.unpack_from(f, data, off)) if rep else []
    names = [n for n, c in rep if c != "*" and not c.endswith("x")]
    out.update(zip(names, vals))
    star = [n for n, c in rep if c == "*"]
    if star:
        out[star[0]] = data[off + struct.calcsize(f):]
    return out


def c_header():
    """firmware/proto.h: command codes, status codes, packed reply/request structs."""
    ctype = {"B": "uint8_t", "H": "uint16_t", "I": "uint32_t", "Q": "uint64_t",
             "b": "int8_t", "h": "int16_t", "i": "int32_t", "q": "int64_t"}
    L = ["/* GENERATED by gateware/tools/proto.py: do not edit. */", "#ifndef PROTO_H", "#define PROTO_H",
         "#include <stdint.h>", "", f"#define PROTO_MAGIC 0x{MAGIC:02X}", f"#define PROTO_VERSION {VERSION}",
         f"#define PROTO_PORT {PORT}", f"#define PROTO_MAX_PAYLOAD {MAX_PAYLOAD}",
         f"#define CONFIG_MAGIC 0x{CONFIG_MAGIC:08X}u", f"#define NO_SLOT 0x{NO_SLOT:04X}", ""]
    for k, v in STATUS.items():
        L.append(f"#define ST_{v} {k}")
    L.append("")
    for name, (code, _, _) in COMMANDS.items():
        L.append(f"#define CMD_{name} 0x{code:02X}")
    L.append("")

    def struct_c(sname, fields):
        out = [f"struct __attribute__((packed)) {sname} {{"]
        for n, c in fields:
            if c == "*":
                out.append(f"\tuint8_t {n}[0];")       # GNU zero-length: some structs have nothing else
            elif c.endswith("x"):
                out.append(f"\tuint8_t {n}[{int(c[:-1]) if c[:-1] else 1}];")
            elif c.endswith("s"):
                out.append(f"\tuint8_t {n}[{int(c[:-1])}];")
            else:
                out.append(f"\t{ctype[c]} {n};")
        out.append("};")
        return out
    L += struct_c("proto_hdr", [("magic", "B"), ("version", "B"), ("cmd", "B"), ("flags", "B"), ("seq", "I")])
    L += struct_c("proto_rhdr", [("magic", "B"), ("version", "B"), ("cmd", "B"), ("flags", "B"), ("seq", "I"),
                                  ("status", "B"), ("pad", "3x")])
    for name, (code, req, rep) in COMMANDS.items():
        if req:
            L += struct_c(f"req_{name.lower()}", req)
        if rep:
            L += struct_c(f"rep_{name.lower()}", rep)
    L += struct_c("dc_config", CONFIG)
    L += struct_c("clock_row", list(zip(CLOCK_ROW_FIELDS, ["B", "B", "H", "I", "I", "I", "I", "I", "I", "i"])))
    L += struct_c("mon_sample", [("i", "q"), ("q", "q")])
    L.append(f"#define CLOCK_ROWS {len(CLOCK_NAMES)}")
    L += struct_c("es_step", [("value", "H"), ("locked", "B"), ("inverted", "B"), ("err0", "I"), ("err1", "I"),
                              ("lag0", "H"), ("lag1", "H"), ("bits", "I")])
    L += ["", "#endif", ""]
    return "\n".join(L)


for _n, (_c, _q, _r) in COMMANDS.items():
    assert all(f != "status" for f, _ in _r), f"{_n}: a reply field may not be called 'status'"

if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    fn = os.path.join(here, "..", "firmware", "proto.h")
    open(fn, "w").write(c_header())
    print("wrote", os.path.normpath(fn))
