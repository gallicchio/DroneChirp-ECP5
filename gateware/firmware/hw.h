/* DroneChirp-ECP5 firmware: everything that touches the hardware goes through these functions.
 *
 * hw_soc.c implements them on the SoC's CSRs (generated/csr.h); hw_sim.c implements them on a model of the
 * registers for the PC simulation (sim_device.c), so the command server, the pattern loader, the eye scan and the
 * capture readout run unchanged on a PC against the real host tool (CLAUDE_PCB.md section 9). */
#ifndef HW_H
#define HW_H
#include <stdint.h>
#include <stddef.h>

#define HW_LANES 2

/* time */
uint32_t hw_us(void);                     /* microseconds, wrapping */
void hw_delay_us(uint32_t us);
uint32_t hw_uptime_s(void);

/* identity */
uint32_t hw_linerate_mbps(void);
uint32_t hw_refclk_khz(void);
uint32_t hw_pattern_depth(void);          /* 40-bit words a lane */
uint32_t hw_capture_fifo(void);
uint32_t hw_sys_clk_hz(void);
int hw_is_25f(void);
const char *hw_ident(void);

/* DCU (dcu_raw.py): status word and controls */
uint32_t hw_dcu_status(void);             /* [0] tx_ready [2:1] rx_ready [4] tx_lol [6:5] rx_lol [8:7] rx_los ... */
uint32_t hw_dcu_resets(void);
void hw_dcu_restart(void);
void hw_dcu_rx_restart(unsigned mask);
int hw_dcu_sci(int write, unsigned sel, unsigned adr, unsigned data, uint8_t *out);
void hw_mem_shut(int on);                 /* 1: the block RAMs on the DCU's clock are shut, before its reference is stopped on
                                             purpose; hw_dcu_restart() ends it: they open again after its lock */
void hw_mem_suspect_clear(void);          /* clears the DCU's sticky flags, mem_suspect among them */
#define DCU_MEM_OPEN(s) (((s) >> 13) & 1)    /* the block RAMs on the DCU's clock may be read (cores/memgate.py) */
#define DCU_MEM_SUSPECT(s) (((s) >> 14) & 1) /* the TX PLL lost lock while they were being read */
#define DCU_TX_READY(s) ((s) & 1)
#define DCU_RX_READY(s, ln) (((s) >> (1 + (ln))) & 1)
#define DCU_TX_LOL(s) (((s) >> 4) & 1)
#define DCU_RX_LOL(s, ln) (((s) >> (5 + (ln))) & 1)

/* pattern RAM and lane settings (cores/datapath.py) */
void hw_pat_write(int lane, uint32_t addr, uint64_t word40);
uint64_t hw_pat_read(int lane, uint32_t addr);
int hw_nco_built(void);                   /* the DDC's NCO tables' port (cores/ddc.py): [13:0] cos, [27:14] sin */
uint32_t hw_nco_read(uint32_t k);
void hw_nco_write(uint32_t k, uint32_t v);
void hw_lane_length(int lane, uint32_t k, uint32_t r);
void hw_lane_start(int lane, uint32_t q0, uint32_t s0);
void hw_lane_source(int lane, unsigned source, unsigned prbs, unsigned txpol, unsigned rxpol);
void hw_lane_fixed(int lane, uint64_t word40);
void hw_lag(int lane, int restart, int clear);

/* both players */
void hw_start(unsigned mode, uint64_t target);
void hw_stop(void);
void hw_pps_control(unsigned clear_mask, unsigned falling_mask);

/* one coherent snapshot of the 125 MHz status (cores/datapath.py Snapshot) */
struct hw_lane_status {
	uint32_t pos;          /* [19:0] position, [20] running */
	uint32_t lag;          /* [15:0] lag bits, [17:16] state (2 = locked), [18] inverted */
	uint64_t bits, errors;
	uint32_t errwords, events;
};
struct hw_pps_status {
	uint64_t edge;         /* [1:0] quarter, [49:2] count */
	uint64_t interval, det;
	uint32_t n, level, pos0, pos1;
};
struct hw_snapshot {
	uint64_t count, start_count;
	uint32_t start_state, n_starts;
	struct hw_lane_status lane[HW_LANES];
	struct hw_pps_status pps[2];
};
int hw_snapshot(struct hw_snapshot *s);
#define LAG_STATE(l) (((l) >> 16) & 3)
#define LAG_BITS(l) ((l) & 0xffff)
#define LAG_INVERTED(l) (((l) >> 18) & 1)

/* the pod's S lines (cores/podio.py) */
void hw_pod_set(int tx_en, int force, int rx_sel, int gnss_en);
uint32_t hw_pod_control(void);
uint32_t hw_pod_status(void);             /* [0] TX_EN pin [3] PWR_ST.  ([1] ALERT_N, [2] alert seen and [31:16] alert
                                             count went with the ALERT_N ball on 2026-11-27: pmcu.c's pod_alert_word()
                                             fills them from its poll of ALERT_LATCH) */
void hw_pmcu_reset(int on);               /* hold PMCU_NRST low (open drain) */
void hw_pmcu_boot0(int on);               /* PMCU_BOOT0 (ball P20, rp13) high: the pMCU's ROM bootloader at its next reset
                                             (recover.c; INTERFACES.md 7).  hw_pod_set() keeps both of these as they are */

/* WDT_KICK's kicker (cores/wdt.py; INTERFACES.md 7).  The firmware kicks from its main loop (wdt_service(), safety.c)
 * and from loops that run longer; a lease lasts 2.1 s, the MAX6369 fires after 10-30 s without an edge */
void hw_wdt_kick(void);                   /* a lease from now; ends the boot grace */
void hw_wdt_stop(void);                   /* no kicks until the FPGA's next reset (the watchdog test) */
uint32_t hw_wdt_status(void);             /* [0] pin [1] toggling [2] no lease since reset [3] stopped [4] free-run
                                             [15:8] bad writes [31:16] leases */
#define WDT_ST_TOGGLING (1u << 1)
#define WDT_ST_GRACE    (1u << 2)
#define WDT_ST_STOPPED  (1u << 3)

/* the MC100EP196B delay, through its TCA6416A (U107) on the pMCU's I2C: delay.c, the same code on the SoC and in the
 * PC model, over hw_i2c_write1/hw_i2c_read1 */
#define HW_DELAY_I2C_ADDR 0x20
#define HW_DELAY_UNREADABLE 0xFFFFu
int hw_delay_set(unsigned value, int setmin, int setmax);   /* LEN low, the word, LEN high; 0 = OK, -1 off or no ACK */
void hw_delay_enable(int on);   /* on: the outputs, then the configuration, then LEN high; off (or no ACK): every
                                   port an input, pulled low: the chip not driven (the board's rule) */
int hw_delay_enabled(void);
unsigned hw_delay_value(void);                               /* the word held (the last set; kept while off) */
unsigned hw_delay_applied(void);   /* D9..D0 as the expander's pins read (0 while off); HW_DELAY_UNREADABLE if no ACK */
int hw_delay_busy(void);                                     /* 0: a set is done when hw_delay_set returns */
/* MON_SEL on the same expander's P16 (since 2026-11-27): the PE42540 U1402's V1, 0 channel A (RF1), 1 channel B (RF2);
 * 10 k down (R1413), so channel A while P16 is an input.  Driven independently of the delay word's enable (delay.c) */
int mon_sel_write(unsigned sel);          /* P16's output bit, then P16 an output; 0 = OK, -1 no ACK */
unsigned mon_sel_value(void);             /* the channel asked for */
int mon_sel_applied(void);                /* P16 as U107's input port reads it: 0 or 1; -1 if no ACK */

/* frequency meters (counts in 1 s) */
uint32_t hw_freq_dp(void);
uint32_t hw_freq_refclk(void);            /* the fabric copy of the refclk, / 16 */
uint32_t hw_freq_eth_rx(void);

/* Every clock the FPGA sees (cores/clkmon.py), in this fixed order; a clock the build lacks reads absent. */
enum { CLK_CLK25, CLK_DP, CLK_P2C, CLK_REF_MON, CLK_RX0, CLK_RX1, CLK_MON_RX, CLK_ETH_RX, CLK_N };
struct hw_clock {
	uint8_t built, present;               /* in this build; counted > 1000 in the last gate */
	uint16_t scale;                       /* counts x scale = edges */
	uint32_t nominal_hz;
	uint32_t gate;                        /* counts in the last 1 s of CLK25 */
	uint32_t pps;                         /* counts between the last two edges of the selected PPS */
	uint32_t pps_total;                   /* the running count at the last PPS edge */
};
struct hw_clocks {
	struct hw_clock c[CLK_N];
	uint32_t pps_present;                 /* [0] GPSDO [1] F9P: an edge in the last 1.5 s */
	uint32_t pps_sys[2];                  /* sys cycles between each PPS's last two edges (CLK25 x 5/2) */
	uint32_t seq;                         /* [7:0] gates, [15:8] PPS gates */
	uint32_t pps_sel;
};
extern const char *const hw_clock_names[CLK_N];
void hw_clocks(struct hw_clocks *c);
void hw_clocks_pps_select(unsigned sel);  /* 0 GPSDO, 1 F9P */

/* the board's inputs (cores/boardin.py) */
uint32_t hw_board_levels(void);           /* [0] BUCK5_PG [1] IMU_INT1 [2] IMU_INT2; [8] IMU built [9] BUCK5_PG built */
int hw_imu_events(int n, uint32_t *count, uint64_t *stamp);   /* edges (mod 65536), dp count at the last */

/* TRIG OUT (cores/trigout.py) */
int hw_trig(unsigned source, unsigned invert, unsigned level, unsigned width);    /* -1 if not built */
uint32_t hw_trig_control(void);
void hw_trig_eyescan(int on);             /* the eye scan's step level (source 3) */

/* The in-flight monitor (cores/monitor.py) */
int hw_mon_built(void);
void hw_mon_rom(unsigned group, unsigned entry, int value);
void hw_mon_config(unsigned source, unsigned invert, unsigned lane, unsigned shift, unsigned mon_sel,
                   uint32_t period_words, uint32_t periods, uint32_t dtheta, int csum_i, int csum_q);
void hw_mon_start(void);
void hw_mon_stop(void);
uint32_t hw_mon_status(void);             /* [0] running [1] done [2] misaligned [3] saturated [4] accumulating
                                             [31:16] periods seen */
int hw_mon_read(unsigned k, int64_t *i, int64_t *q);      /* 0, or -1 if the readout did not settle */
uint32_t hw_dcu1_status(void);            /* DCU1's status word, as hw_dcu_status; 0 if not built */
int hw_dcu1_built(void);
int hw_mon_sel(unsigned sel);             /* the monitor's RF switch: 0 channel A's tap, 1 channel B's: the CSR (a
                                             record of the request) and U107's P16 (mon_sel_write); -1 no ACK */
unsigned hw_mon_sel_get(void);
void hw_dcu1_tx(unsigned source, int idle);  /* the test port: 0 zeros, 1 lane 0, 2 lane 1; electrical idle */

/* the pMCU's I2C (two-byte sub-addresses, high byte first) */
int hw_i2c_read(unsigned addr7, unsigned sub, uint8_t *buf, unsigned n);
int hw_i2c_write(unsigned addr7, unsigned sub, const uint8_t *buf, unsigned n);
/* the same bus with a one-byte command (the TCA6416A's); the read sends a repeated start (its data sheet 8.6.4.2) */
int hw_i2c_read1(unsigned addr7, unsigned cmd, uint8_t *buf, unsigned n);
int hw_i2c_write1(unsigned addr7, unsigned cmd, const uint8_t *buf, unsigned n);
/* the same bus, raw: START, address, n bytes, STOP, nothing else (the STM32 ROM bootloader's frames, ST AN4221:
 * recover.c).  0, or -1 if the address or a written byte was not acknowledged */
int hw_i2c_raw_write(unsigned addr7, const uint8_t *buf, unsigned n);
int hw_i2c_raw_read(unsigned addr7, uint8_t *buf, unsigned n);

/* RX capture (cores/capture.py) */
void hw_capture_arm(unsigned lanes, unsigned decim_index, unsigned trigger, unsigned source, uint32_t words,
                    uint64_t target, uint32_t base0, uint32_t base1);
int hw_ddc(unsigned enable, unsigned shift, uint32_t dtheta0, uint32_t dtheta1);   /* 0, or -1 if not built */
void hw_capture_abort(void);
uint32_t hw_capture_status(void);         /* [0] armed [1] running [2] done [5:4] overflow [9:8] idle */
uint64_t hw_capture_start_count(void);
uint32_t hw_capture_dma(int lane);        /* 16-bit beats written */
const uint8_t *hw_sdram(uint32_t offset); /* a pointer into the SDRAM (capture buffers) */
uint32_t hw_sdram_capture_offset(void);
uint32_t hw_sdram_capture_bytes(void);    /* per lane */

/* SPI flash (the map: soc.py FLASH; safety.h).  Erase and write refuse anything outside [firmware, golden):
 * flash_writable() (safety.c), the same check on the SoC and in the PC model */
int hw_flash_read(uint32_t offset, void *buf, uint32_t n);
int hw_flash_erase(uint32_t offset, uint32_t n);            /* whole 64 kB blocks (the SoC's erase size) */
int hw_flash_write(uint32_t offset, const void *buf, uint32_t n);
uint32_t hw_flash_offset(const char *what);   /* "bitstream" "firmware" "pmcu" "config" "patterns" "golden"
                                                 "golden_firmware" "golden_pmcu" "jump"; anything else: "firmware" */
/* the W25Q128JV's status registers (its data sheet 7.1, 8.2.4, 8.2.5): n = 1 (05h/01h), 2 (35h/31h), 3 (15h/11h).
 * The write is non-volatile: 06h, then the register's command with one byte (on the JV, 01h with one byte leaves
 * SR2 alone), then BUSY polled until clear (tW 15 ms at most).  0, or -1 (no answer, a time-out) */
int hw_flash_sr_read(unsigned n, uint8_t *v);
int hw_flash_sr_write(unsigned n, uint8_t v);
/* the flash's own 64-bit number (W25Q128JV data sheet, Read Unique ID, 4Bh): what makes two boards' network addresses
 * differ (config.c).  0, or -1: no answer, two reads that differ, or all bits alike */
int hw_flash_uid(uint8_t id[8]);

/* the Etherbone core's addresses, and raw bus access */
void hw_eb_addr(const uint8_t *mac, uint32_t ip);
uint32_t hw_bus_read(uint32_t addr);
void hw_bus_write(uint32_t addr, uint32_t value);

/* a scratch buffer in the SDRAM for pattern staging (at least 64 kB) */
uint8_t *hw_stage(void);
uint32_t hw_stage_size(void);
/* another for a pMCU image (recover.c), 128 kB */
uint8_t *hw_pmcu_stage(void);
uint32_t hw_pmcu_stage_size(void);

void hw_reboot(void);
#endif
