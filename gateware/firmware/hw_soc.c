/* hw.h on the DroneChirp-ECP5 SoC: the generated CSR accessors (build/<variant>/software/include/generated/csr.h,
 * from soc.py and cores/).  Bit layouts are the CSRField definitions in dcu_raw.py, cores/datapath.py,
 * cores/podio.py and cores/capture.py. */
#include <string.h>
#include <generated/csr.h>
#include <generated/mem.h>
#include <generated/soc.h>
#include <system.h>
#include <i2c.h>
#include <libliteeth/udp.h>
#include <liblitespi/spiflash.h>
#include "hw.h"
#include "safety.h"

#define CYCLES_PER_US (CONFIG_CLOCK_FREQUENCY / 1000000)          /* 62.5: kept exact below */

static uint64_t cycles(void)
{
	timer0_uptime_latch_write(1);
	return timer0_uptime_cycles_read();
}
uint32_t hw_us(void) { return (uint32_t)(cycles() * 1000000ull / CONFIG_CLOCK_FREQUENCY); }
void hw_delay_us(uint32_t us)
{
	uint64_t end = cycles() + (uint64_t)us * CONFIG_CLOCK_FREQUENCY / 1000000;
	while (cycles() < end)
		;
}
uint32_t hw_uptime_s(void) { return (uint32_t)(cycles() / CONFIG_CLOCK_FREQUENCY); }

uint32_t hw_linerate_mbps(void) { return LINERATE_MBPS; }
uint32_t hw_refclk_khz(void) { return REFCLK_KHZ; }
uint32_t hw_pattern_depth(void) { return PATTERN_DEPTH; }
#ifdef CAPTURE_FIFO_WORDS
uint32_t hw_capture_fifo(void) { return CAPTURE_FIFO_WORDS; }
#else
uint32_t hw_capture_fifo(void) { return 0; }
#endif
uint32_t hw_sys_clk_hz(void) { return CONFIG_CLOCK_FREQUENCY; }
int hw_is_25f(void) { return PATTERN_DEPTH < 10240; }
const char *hw_ident(void) { return CONFIG_IDENTIFIER; }

/* DCU ----------------------------------------------------------------------------------------------------- */
#define DCU_RX_ENABLE (3u << 4)
uint32_t hw_dcu_status(void) { return dcu_status_read(); }
uint32_t hw_dcu_resets(void) { return dcu_resets_read(); }
#define DCU_MEM_SHUT (1u << 16)             /* stays as it was set, by hw_mem_shut() or over REG_WRITE */
static void dcu_ctl(uint32_t pulses) { dcu_control_write((dcu_control_read() & DCU_MEM_SHUT) | DCU_RX_ENABLE | pulses); }
void hw_dcu_restart(void)
{
	dcu_ctl(1);
	dcu_control_write(DCU_RX_ENABLE);       /* a write later: by now the sequencer itself keeps the memories shut */
}
void hw_dcu_rx_restart(unsigned mask) { dcu_ctl((mask & 3) << 1); }
void hw_mem_suspect_clear(void) { dcu_ctl(1u << 12); }
void hw_mem_shut(int on)
{
	dcu_control_write(DCU_RX_ENABLE | (on ? DCU_MEM_SHUT : 0));
	hw_delay_us(2);
}
int hw_dcu_sci(int write, unsigned sel, unsigned adr, unsigned data, uint8_t *out)
{
	dcu_sci_sel_write(sel);
	dcu_sci_adr_write(adr);
	dcu_sci_dat_w_write(data);
	dcu_sci_ctrl_write(write ? 2 : 1);
	for (int i = 0; i < 1000; i++) {
		uint32_t s = dcu_sci_status_read();
		if (s & 1) {
			*out = (s >> 8) & 0xff;
			return 0;
		}
	}
	return -1;
}

/* pattern RAMs and lanes ---------------------------------------------------------------------------------- */
void hw_pat_write(int lane, uint32_t addr, uint64_t w)
{
	datapath_pat_addr_write(((uint32_t)lane << 16) | addr);
	datapath_pat_data0_write((uint32_t)w);
	datapath_pat_data1_write((uint32_t)(w >> 32) & 0xff);      /* writes the word */
}
uint64_t hw_pat_read(int lane, uint32_t addr)
{
	datapath_pat_addr_write(((uint32_t)lane << 16) | addr);
	(void)datapath_pat_rdata0_read();                          /* the RAM's read port has a cycle of latency */
	return datapath_pat_rdata0_read() | ((uint64_t)datapath_pat_rdata1_read() << 32);
}
#ifdef CSR_DDCS_BASE
int hw_nco_built(void) { return 1; }
uint32_t hw_nco_read(uint32_t k)
{
	ddcs_table_adr_write(k);
	(void)ddcs_table_rdata_read();                             /* as the pattern RAM: a cycle of latency */
	return ddcs_table_rdata_read();
}
void hw_nco_write(uint32_t k, uint32_t v)
{
	ddcs_table_adr_write(k);
	ddcs_table_data_write(v);                                  /* writes the entry */
}
#else
int hw_nco_built(void) { return 0; }
uint32_t hw_nco_read(uint32_t k) { (void)k; return 0; }
void hw_nco_write(uint32_t k, uint32_t v) { (void)k; (void)v; }
#endif
static uint32_t lane_ctl[2] = {1 | (3 << 2) | (1 << 8), 1 | (3 << 2) | (1 << 8)};   /* PRBS-31, lag enabled */
static void lane_ctl_write(int lane, uint32_t v)
{
	if (lane) datapath_lane1_control_write(v); else datapath_lane0_control_write(v);
}
void hw_lane_length(int lane, uint32_t k, uint32_t r)
{
	uint32_t v = k | (r << 16);
	if (lane) datapath_lane1_length_write(v); else datapath_lane0_length_write(v);
}
void hw_lane_start(int lane, uint32_t q0, uint32_t s0)
{
	uint32_t v = q0 | (s0 << 16);
	if (lane) datapath_lane1_start_write(v); else datapath_lane0_start_write(v);
}
void hw_lane_source(int lane, unsigned source, unsigned prbs, unsigned txpol, unsigned rxpol)
{
	lane_ctl[lane] = (source & 3) | (prbs & 3) << 2 | (txpol & 1) << 4 | (rxpol & 1) << 5 | 1u << 8;
	lane_ctl_write(lane, lane_ctl[lane]);
}
void hw_lane_fixed(int lane, uint64_t w)
{
	if (lane) datapath_lane1_fixed_write(w); else datapath_lane0_fixed_write(w);
}
void hw_lag(int lane, int restart, int clear)
{
	lane_ctl_write(lane, lane_ctl[lane] | (restart ? 1u << 9 : 0) | (clear ? 1u << 10 : 0));
}

static uint32_t dp_ctl;            /* the datapath CONTROL's level bits: start mode [5:4], PPS falling [13:12] */
void hw_start(unsigned mode, uint64_t target)
{
	datapath_target_write(target);
	dp_ctl = (dp_ctl & ~(3u << 4)) | (mode & 3) << 4;
	datapath_control_write(dp_ctl);
	datapath_control_write(dp_ctl | 1u << 1);                  /* arm */
}
void hw_stop(void) { datapath_control_write(dp_ctl | 1u << 2); }
void hw_pps_control(unsigned clear, unsigned falling)
{
	dp_ctl = (dp_ctl & ~(3u << 12)) | (falling & 3) << 12;
	datapath_control_write(dp_ctl | (clear & 3) << 8);
}

int hw_snapshot(struct hw_snapshot *s)
{
	uint32_t seq = datapath_snap_seq_read();
	datapath_snap_request_write(1);
	for (int i = 0; i < 1000 && datapath_snap_seq_read() == seq; i++)
		;
	if (datapath_snap_seq_read() == seq)
		return -1;
	s->count = datapath_count_read();
	s->start_state = datapath_start_state_read();
	s->start_count = datapath_start_count_read();
	s->n_starts = datapath_n_starts_read();
	s->lane[0].pos = datapath_lane0_pos_read(); s->lane[0].lag = datapath_lane0_lag_read();
	s->lane[0].bits = datapath_lane0_bits_read(); s->lane[0].errors = datapath_lane0_errors_read();
	s->lane[0].errwords = datapath_lane0_errwords_read(); s->lane[0].events = datapath_lane0_events_read();
	s->lane[1].pos = datapath_lane1_pos_read(); s->lane[1].lag = datapath_lane1_lag_read();
	s->lane[1].bits = datapath_lane1_bits_read(); s->lane[1].errors = datapath_lane1_errors_read();
	s->lane[1].errwords = datapath_lane1_errwords_read(); s->lane[1].events = datapath_lane1_events_read();
	s->pps[0].edge = datapath_pps_gpsdo_edge_read(); s->pps[0].interval = datapath_pps_gpsdo_interval_read();
	s->pps[0].n = datapath_pps_gpsdo_n_read(); s->pps[0].level = datapath_pps_gpsdo_level_read();
	s->pps[0].det = datapath_pps_gpsdo_det_read();
	s->pps[0].pos0 = datapath_pps_gpsdo_pos0_read(); s->pps[0].pos1 = datapath_pps_gpsdo_pos1_read();
	s->pps[1].edge = datapath_pps_f9p_edge_read(); s->pps[1].interval = datapath_pps_f9p_interval_read();
	s->pps[1].n = datapath_pps_f9p_n_read(); s->pps[1].level = datapath_pps_f9p_level_read();
	s->pps[1].det = datapath_pps_f9p_det_read();
	s->pps[1].pos0 = datapath_pps_f9p_pos0_read(); s->pps[1].pos1 = datapath_pps_f9p_pos1_read();
	return 0;
}

/* the pod's S lines ------------------------------------------------------------------------------------------ */
static uint32_t pod_pmcu_bits;     /* CONTROL[4] PMCU_NRST held low, [5] PMCU_BOOT0 high: kept by hw_pod_set() */
void hw_pod_set(int tx_en, int force, int rx_sel, int gnss_en)
{
	podio_control_write((tx_en & 1) | (force & 1) << 1 | (rx_sel & 1) << 2 | (gnss_en & 1) << 3 | pod_pmcu_bits);
}
uint32_t hw_pod_control(void) { return podio_control_read() & 0xf; }
uint32_t hw_pod_status(void) { return podio_status_read(); }     /* [0] TX_EN pin, [3] PWR_ST (ALERT_N: pmcu.c) */
void hw_pmcu_reset(int on)
{
	pod_pmcu_bits = (pod_pmcu_bits & ~(1u << 4)) | (on ? 1u << 4 : 0);
	podio_control_write(hw_pod_control() | pod_pmcu_bits);
}
void hw_pmcu_boot0(int on)
{
	pod_pmcu_bits = (pod_pmcu_bits & ~(1u << 5)) | (on ? 1u << 5 : 0);
	podio_control_write(hw_pod_control() | pod_pmcu_bits);
}

/* WDT_KICK's kicker (cores/wdt.py) */
void hw_wdt_kick(void) { wdt_kick_write(WDT_KICK_KEY); }
void hw_wdt_stop(void) { wdt_kick_write(WDT_STOP_KEY); }
uint32_t hw_wdt_status(void) { return wdt_status_read(); }

/* The MC100EP196B's word is an I2C write to its TCA6416A (U107, 0x20): delay.c, over hw_i2c_write1/hw_i2c_read1
 * below.  The gateware has no delay core since 2026-11-25. */

static uint32_t freq_of(int id) { struct hw_clocks c; hw_clocks(&c); return c.c[id].gate; }
uint32_t hw_freq_dp(void) { return freq_of(CLK_DP); }
uint32_t hw_freq_refclk(void) { return freq_of(CLK_P2C); }
uint32_t hw_freq_eth_rx(void) { return freq_of(CLK_ETH_RX); }

/* the clock meters (cores/clkmon.py): one meter at a time through `sel`; the firmware subtracts the latches.
 * A row is kept only if the PPS and gate sequence did not move while it was read. */
const char *const hw_clock_names[CLK_N] = {"clk25", "dp", "p2c", "ref_mon", "rx0", "rx1", "mon_rx", "eth_rx"};
static uint32_t clkmon_ctl;
static void clk_row(struct hw_clocks *c, int id, int index, unsigned scale, uint32_t nominal, uint32_t present)
{
	struct hw_clock *r = &c->c[id];
	r->built = 1;
	r->scale = scale;
	r->nominal_hz = nominal;
	r->present = (present >> index) & 1;
	clkmon_control_write((clkmon_ctl & 1) | (uint32_t)index << 8);
	for (int t = 0; t < 4; t++) {
		uint32_t s0 = clkmon_seq_read();
		busy_wait_us(1);                      /* the latch mux is registered: let it follow `sel` */
		uint32_t gt = clkmon_gate_total_read(), gp = clkmon_gate_prev_read();
		uint32_t pt = clkmon_pps_total_read(), pp = clkmon_pps_prev_read();
		if (clkmon_seq_read() == s0) {
			r->gate = gt - gp;
			r->pps = pt - pp;
			r->pps_total = pt;
			return;
		}
	}
}
#define CLK_ROW(ID, UP) clk_row(c, ID, CLKMON_##UP##_INDEX, CLKMON_##UP##_SCALE, CLKMON_##UP##_NOMINAL, present)
void hw_clocks(struct hw_clocks *c)
{
	memset(c, 0, sizeof(*c));
	uint32_t present = clkmon_present_read();
#ifdef CLKMON_CLK25_INDEX
	CLK_ROW(CLK_CLK25, CLK25);
#endif
#ifdef CLKMON_DP_INDEX
	CLK_ROW(CLK_DP, DP);
#endif
#ifdef CLKMON_P2C_INDEX
	CLK_ROW(CLK_P2C, P2C);
#endif
#ifdef CLKMON_REF_MON_INDEX
	CLK_ROW(CLK_REF_MON, REF_MON);
#endif
#ifdef CLKMON_RX0_INDEX
	CLK_ROW(CLK_RX0, RX0);
#endif
#ifdef CLKMON_RX1_INDEX
	CLK_ROW(CLK_RX1, RX1);
#endif
#ifdef CLKMON_MON_RX_INDEX
	CLK_ROW(CLK_MON_RX, MON_RX);
#endif
#ifdef CLKMON_ETH_RX_INDEX
	CLK_ROW(CLK_ETH_RX, ETH_RX);
#endif
	c->pps_present = (present >> 16) & 3;
	c->pps_sys[0] = clkmon_pps_sys0_read();
	c->pps_sys[1] = clkmon_pps_sys1_read();
	c->seq = clkmon_seq_read();
	c->pps_sel = clkmon_ctl & 1;
}
void hw_clocks_pps_select(unsigned sel) { clkmon_ctl = sel & 1; clkmon_control_write(clkmon_ctl); }

/* the board's inputs (cores/boardin.py) */
uint32_t hw_board_levels(void) { return boardin_levels_read(); }
int hw_imu_events(int n, uint32_t *count, uint64_t *stamp)
{
#ifdef CSR_BOARDIN_IMU0_STAMP_ADDR
	for (int t = 0; t < 4; t++) {
		uint32_t c0 = boardin_counts_read();
		uint64_t st = n ? boardin_imu1_stamp_read() : boardin_imu0_stamp_read();
		if (boardin_counts_read() == c0) {
			*count = (c0 >> (16 * n)) & 0xffff;
			*stamp = st;
			return 0;
		}
	}
	return -1;
#else
	(void)n; *count = 0; *stamp = 0;
	return -1;
#endif
}

/* TRIG OUT */
static uint32_t trig_ctl = 125u << 16;
int hw_trig(unsigned source, unsigned invert, unsigned level, unsigned width)
{
	trig_ctl = (source & 7) | (level & 1) << 4 | (invert & 1) << 5 | (trig_ctl & (1u << 6)) | (width & 0xffff) << 16;
	trig_control_write(trig_ctl);
#ifdef WITH_TRIG_OUT
	return 0;
#else
	return -1;                            /* the logic is there, the pin is not */
#endif
}
uint32_t hw_trig_control(void) { return trig_ctl; }
void hw_trig_eyescan(int on)
{
	trig_ctl = (trig_ctl & ~(1u << 6)) | (on ? 1u << 6 : 0);
	trig_control_write(trig_ctl);
}

/* the monitor and DCU1 */
#ifdef WITH_MONITOR
static uint32_t mon_ctl = 12u << 12;
int hw_mon_built(void) { return 1; }
void hw_mon_rom(unsigned group, unsigned entry, int value)
{
	monitor_rom_write(((uint32_t)value & 0x3ff) | (entry & 15) << 16 | (group & 63) << 20);
	monitor_rom_we_write(1);
}
void hw_mon_config(unsigned source, unsigned invert, unsigned lane, unsigned shift, unsigned mon_sel,
                   uint32_t period_words, uint32_t periods, uint32_t dtheta, int csum_i, int csum_q)
{
	mon_ctl = (source & 7) << 4 | (invert & 1) << 7 | (lane & 1) << 8 | (shift & 31) << 12 | (mon_sel & 1) << 20;
	monitor_control_write(mon_ctl);
	hw_mon_sel(mon_sel);                  /* control[20] only records it: the switch is U107's P16 (delay.c) */
	monitor_period_write((period_words & 0xffff) | (periods & 0xffff) << 16);
	monitor_dtheta_write(dtheta);
	monitor_csum_write(((uint32_t)csum_i & 0xffff) | ((uint32_t)csum_q & 0xffff) << 16);
}
void hw_mon_start(void) { busy_wait_us(2); monitor_control_write(mon_ctl | 1); }
void hw_mon_stop(void) { monitor_control_write(mon_ctl | 2); }
uint32_t hw_mon_status(void) { return monitor_status_read(); }
static int64_t sext36(uint64_t v) { v &= (1ull << 36) - 1; return (v >> 35) ? (int64_t)(v - (1ull << 36)) : (int64_t)v; }
int hw_mon_read(unsigned k, int64_t *i, int64_t *q)
{
	monitor_rd_adr_write(k);
	for (int t = 0; t < 1000; t++)
		if (monitor_rd_echo_read() == k) {
			busy_wait_us(1);               /* the data's synchroniser settles with the echo's, +-1 cycle */
			*i = sext36(monitor_rd_i_read());
			*q = sext36(monitor_rd_q_read());
			return 0;
		}
	return -1;
}
#else
int hw_mon_built(void) { return 0; }
void hw_mon_rom(unsigned group, unsigned entry, int value) { (void)group; (void)entry; (void)value; }
void hw_mon_config(unsigned source, unsigned invert, unsigned lane, unsigned shift, unsigned mon_sel,
                   uint32_t period_words, uint32_t periods, uint32_t dtheta, int csum_i, int csum_q)
{
	(void)source; (void)invert; (void)lane; (void)shift; (void)mon_sel; (void)period_words; (void)periods;
	(void)dtheta; (void)csum_i; (void)csum_q;
}
void hw_mon_start(void) {}
void hw_mon_stop(void) {}
uint32_t hw_mon_status(void) { return 0; }
int hw_mon_read(unsigned k, int64_t *i, int64_t *q) { (void)k; *i = *q = 0; return -1; }
#endif
#ifdef CSR_DCU1_BASE
uint32_t hw_dcu1_status(void) { return dcu1_status_read(); }
void hw_dcu1_tx(unsigned source, int idle)
{
	dcu1_tx_source_write(source & 3);
	dcu1_control_write(1u << 4 | (idle ? 1u : 0) << 8);   /* rx_enable 0b01 (ch0 only), tx_idle ch0 */
}
int hw_dcu1_built(void) { return 1; }
#else
uint32_t hw_dcu1_status(void) { return 0; }
void hw_dcu1_tx(unsigned source, int idle) { (void)source; (void)idle; }
int hw_dcu1_built(void) { return 0; }
#endif
/* The monitor's RF switch.  Since 2026-11-27 (the coordinator's item 4, M1) it is U107's P16, not ball P20: the CSR
 * (mon_ctl.sel, or the correlator's control[20]) records the channel asked for, and mon_sel_write() (delay.c) drives the
 * switch, 0 = P16 low = channel A, 1 = P16 high = channel B, as the PE42540's truth table and gen/sch_telem.py have it.
 * (The ball was driven inverted, so CSR 0 selected channel B: fixed with the move.) */
static unsigned mon_sel_now;
int hw_mon_sel(unsigned sel)
{
	mon_sel_now = sel & 1;
#if defined(CSR_MON_CTL_BASE)
	mon_ctl_sel_write(mon_sel_now);
#elif defined(WITH_MONITOR)
	mon_ctl = (mon_ctl & ~(1u << 20)) | mon_sel_now << 20;
	monitor_control_write(mon_ctl);
#endif
	return mon_sel_write(mon_sel_now);
}
unsigned hw_mon_sel_get(void) { return mon_sel_now; }

/* the pMCU's I2C: libbase's bit-banged master (I2C_FREQ_HZ, 100 kHz), two-byte sub-addresses */
int hw_i2c_read(unsigned addr7, unsigned sub, uint8_t *buf, unsigned n)
{
	return i2c_read(addr7, sub, buf, n, true, 2) ? 0 : -1;
}
int hw_i2c_write(unsigned addr7, unsigned sub, const uint8_t *buf, unsigned n)
{
	return i2c_write(addr7, sub, buf, n, 2) ? 0 : -1;
}
/* the same bus, one-byte commands (the delay word's TCA6416A); its reads take a repeated start, not a stop */
int hw_i2c_read1(unsigned addr7, unsigned cmd, uint8_t *buf, unsigned n)
{
	return i2c_read(addr7, cmd, buf, n, false, 1) ? 0 : -1;
}
int hw_i2c_write1(unsigned addr7, unsigned cmd, const uint8_t *buf, unsigned n)
{
	return i2c_write(addr7, cmd, buf, n, 1) ? 0 : -1;
}

/* Raw frames (the STM32 ROM bootloader's, recover.c): libbase's i2c_read always writes a sub-address first, so these
 * drive the same bit-banged master (the i2c0 CSRs) themselves, with libbase's sequence and timing (100 kHz: a
 * quarter period of 2.5 us, rounded up) and its bounded wait for a stretched SCL */
#define I2C_W(oe, scl, sda) i2c0_w_write(((oe) << CSR_I2C0_W_OE_OFFSET) | ((scl) << CSR_I2C0_W_SCL_OFFSET) | \
                                         ((sda) << CSR_I2C0_W_SDA_OFFSET))
static void i2q(void) { busy_wait_us(3); }
static int i2_sda(void) { return (i2c0_r_read() >> CSR_I2C0_R_SDA_OFFSET) & 1; }
static void i2_scl_wait(void)
{
	for (int t = 0; t < 35000 && !((i2c0_r_read() >> CSR_I2C0_R_SCL_OFFSET) & 1); t++)
		busy_wait_us(1);
}
static void i2_start(void) { I2C_W(1, 1, 1); i2q(); I2C_W(1, 1, 0); i2q(); I2C_W(1, 0, 0); i2q(); }
static void i2_stop(void) { I2C_W(1, 0, 0); i2q(); I2C_W(1, 1, 0); i2_scl_wait(); i2q(); I2C_W(1, 1, 1); i2q(); I2C_W(0, 1, 1); }
static void i2_txbit(int v) { I2C_W(1, 0, v); i2q(); I2C_W(1, 1, v); i2_scl_wait(); i2q(); i2q(); I2C_W(1, 0, v); i2q(); }
static int i2_rxbit(void)
{
	I2C_W(0, 0, 0); i2q(); I2C_W(0, 1, 0); i2_scl_wait(); i2q();
	int v = i2_sda();
	i2q(); I2C_W(0, 0, 0); i2q();
	return v;
}
static int i2_tx(uint8_t b)
{
	I2C_W(1, 0, 0);
	for (int i = 0; i < 8; i++, b <<= 1)
		i2_txbit((b >> 7) & 1);
	I2C_W(0, 0, 0);
	return i2_rxbit() == 0;                           /* ACK */
}
static uint8_t i2_rx(int ack)
{
	uint8_t d = 0;
	for (int i = 0; i < 8; i++)
		d = (uint8_t)(d << 1 | i2_rxbit());
	i2_txbit(!ack);
	I2C_W(0, 0, 0);
	return d;
}
int hw_i2c_raw_write(unsigned addr7, const uint8_t *buf, unsigned n)
{
	i2_start();
	int ok = i2_tx((uint8_t)(addr7 << 1));
	for (unsigned i = 0; ok && i < n; i++)
		ok = i2_tx(buf[i]);
	i2_stop();
	return ok ? 0 : -1;
}
int hw_i2c_raw_read(unsigned addr7, uint8_t *buf, unsigned n)
{
	i2_start();
	int ok = i2_tx((uint8_t)(addr7 << 1 | 1));
	for (unsigned i = 0; ok && i < n; i++)
		buf[i] = i2_rx(i + 1 < n);                    /* ACK every byte but the last */
	i2_stop();
	return ok ? 0 : -1;
}

/* capture ------------------------------------------------------------------------------------------------- */
#ifdef CSR_CAPTURE_BASE
void hw_capture_arm(unsigned lanes, unsigned decim, unsigned trigger, unsigned source, uint32_t words,
                    uint64_t target, uint32_t base0, uint32_t base1)
{
	capture_words_write(words);
	capture_target_write(target);
	capture_base0_write(base0);
	capture_base1_write(base1);
	capture_control_write(1 | (trigger & 3) << 4 | (lanes & 3) << 8 | (decim & 7) << 12 | (source & 3) << 16);
}
void hw_capture_abort(void) { capture_control_write(2 | 3u << 8); }
uint32_t hw_capture_status(void) { return capture_status_read(); }
uint64_t hw_capture_start_count(void) { return capture_start_count_read(); }
uint32_t hw_capture_dma(int lane) { return lane ? capture_dma1_read() : capture_dma0_read(); }
uint32_t hw_sdram_capture_offset(void) { return SDRAM_CAPTURE_OFFSET; }
#else
void hw_capture_arm(unsigned l, unsigned d, unsigned t, unsigned s, uint32_t w, uint64_t g, uint32_t b0,
                    uint32_t b1) {}
void hw_capture_abort(void) {}
uint32_t hw_capture_status(void) { return 0; }
uint64_t hw_capture_start_count(void) { return 0; }
uint32_t hw_capture_dma(int lane) { return 0; }
uint32_t hw_sdram_capture_offset(void) { return 16u << 20; }
#endif
int hw_ddc(unsigned enable, unsigned shift, uint32_t dtheta0, uint32_t dtheta1)
{
#ifdef CSR_DDCS_BASE
	ddcs_dtheta0_write(dtheta0);
	ddcs_dtheta1_write(dtheta1);
	ddcs_control_write((enable & 3) | (shift & 31) << 8);
	return 0;
#else
	return -1;
#endif
}
uint32_t hw_sdram_capture_bytes(void) { return (MAIN_RAM_SIZE - hw_sdram_capture_offset()) / 2; }
const uint8_t *hw_sdram(uint32_t off)
{
	flush_l2_cache();               /* the DMA wrote around the L2 cache: drop its stale lines */
	return (const uint8_t *)(MAIN_RAM_BASE + off);
}

/* SPI flash: memory-mapped reads, liblitespi erases (64 kB blocks) and programs ----------------------------- */
int hw_flash_read(uint32_t off, void *buf, uint32_t n)
{
	if (off > SPIFLASH_SIZE || n > SPIFLASH_SIZE - off)
		return -1;
	flush_cpu_dcache();                              /* the flash may have been written since it was cached */
	memcpy(buf, (const void *)(SPIFLASH_BASE + off), n);
	return 0;
}
int hw_flash_erase(uint32_t off, uint32_t n)
{
	if (!flash_writable(off, n))                     /* never the bitstream, never the golden region (safety.c) */
		return -1;
	uint32_t a = off & ~(SPIFLASH_MODULE_ERASE_SIZE - 1);
	uint32_t e = (off + n - 1) | (SPIFLASH_MODULE_ERASE_SIZE - 1);      /* the last byte of the last block */
	if (!flash_writable(a, e - a + 1))               /* the whole blocks too */
		return -1;
	spiflash_erase_range(a, e - a + 1);
	return 0;
}
int hw_flash_write(uint32_t off, const void *buf, uint32_t n)
{
	if (!flash_writable(off, n))
		return -1;
	return spiflash_write_stream(off, (uint8_t *)buf, n) < 0 ? -1 : 0;
}
uint32_t hw_flash_offset(const char *w)
{
	if (!strcmp(w, "bitstream")) return FLASH_BITSTREAM_OFFSET;
	if (!strcmp(w, "pmcu")) return FLASH_PMCU_OFFSET;
	if (!strcmp(w, "config")) return FLASH_CONFIG_OFFSET;
	if (!strcmp(w, "patterns")) return FLASH_PATTERNS_OFFSET;
	if (!strcmp(w, "golden")) return FLASH_GOLDEN_OFFSET;
	if (!strcmp(w, "golden_firmware")) return FLASH_GOLDEN_FIRMWARE_OFFSET;
	if (!strcmp(w, "golden_pmcu")) return FLASH_GOLDEN_PMCU_OFFSET;
	if (!strcmp(w, "jump")) return FLASH_JUMP_OFFSET;
	return FLASH_FIRMWARE_OFFSET;
}

/* The status registers, through the LiteSPI master's CSRs as liblitespi's transfer_cmd() drives them (its own
 * helpers are static): 8-bit single-line transfers with CS held for the whole command.  Every wait is bounded. */
#define SM_TIMEOUT 100000
static void sm_phyconfig(void)
{
	spiflash_master_phyconfig_write(
		(8u & ((1u << CSR_SPIFLASH_MASTER_PHYCONFIG_LEN_SIZE) - 1)) << CSR_SPIFLASH_MASTER_PHYCONFIG_LEN_OFFSET |
		(1u & ((1u << CSR_SPIFLASH_MASTER_PHYCONFIG_WIDTH_SIZE) - 1)) << CSR_SPIFLASH_MASTER_PHYCONFIG_WIDTH_OFFSET |
		(1u & ((1u << CSR_SPIFLASH_MASTER_PHYCONFIG_MASK_SIZE) - 1)) << CSR_SPIFLASH_MASTER_PHYCONFIG_MASK_OFFSET);
}
static int sm_ready(int bit_offset)
{
	for (int t = 0; t < SM_TIMEOUT; t++)
		if ((spiflash_master_status_read() >> bit_offset) & 1)
			return 1;
	return 0;
}
static int sm_xfer(const uint8_t *tx, uint8_t *rx, unsigned n)
{
	int ok = 1;
	for (int t = 0; t < 64 && ((spiflash_master_status_read() >> CSR_SPIFLASH_MASTER_STATUS_RX_READY_OFFSET) & 1); t++)
		(void)spiflash_master_rxtx_read();               /* an empty receive queue first */
	sm_phyconfig();
	spiflash_master_cs_write(1);
	for (unsigned i = 0; ok && i < n; i++) {
		ok = sm_ready(CSR_SPIFLASH_MASTER_STATUS_TX_READY_OFFSET);
		if (ok) spiflash_master_rxtx_write(tx[i]);
		ok = ok && sm_ready(CSR_SPIFLASH_MASTER_STATUS_RX_READY_OFFSET);
		if (ok) rx[i] = (uint8_t)spiflash_master_rxtx_read();
	}
	spiflash_master_cs_write(0);
	return ok ? 0 : -1;
}
int hw_flash_sr_read(unsigned n, uint8_t *v)
{
	static const uint8_t cmd[3] = {0x05, 0x35, 0x15};
	if (n < 1 || n > 3)
		return -1;
	/* the register repeats while CS stays low (data sheet 8.2.4): four bytes, and the last two must agree
	 * (liblitespi takes the fourth byte too, its FIXME: the first after the command was not reliable) */
	for (int t = 0; t < 3; t++) {
		uint8_t tx[4] = {cmd[n - 1], 0, 0, 0}, rx[4] = {0};
		if (sm_xfer(tx, rx, 4) == 0 && rx[2] == rx[3]) {
			*v = rx[3];
			return 0;
		}
	}
	return -1;
}
int hw_flash_sr_write(unsigned n, uint8_t v)
{
	static const uint8_t cmd[3] = {0x01, 0x31, 0x11};
	uint8_t rx[2], we = 0x06, tx[2] = {cmd[(n - 1) % 3], v};
	if (n < 1 || n > 3 || sm_xfer(&we, rx, 1) || sm_xfer(tx, rx, 2))
		return -1;
	for (int ms = 0; ms < 50; ms++) {                     /* tW: 10 ms typical, 15 ms at most */
		uint8_t s1;
		busy_wait_us(1000);
		if (hw_flash_sr_read(1, &s1) == 0 && !(s1 & SR1_BUSY))
			return 0;
	}
	return -1;
}
int hw_flash_uid(uint8_t id[8])
{
	uint8_t tx[13] = {0x4B}, a[13], b[13];                /* the command, four dummy bytes, then 64 bits */
	int same = 0;                                         /* bytes that are all 0 or all 1: an open or stuck data line */
	if (sm_xfer(tx, a, 13) || sm_xfer(tx, b, 13))
		return -1;
	for (int i = 0; i < 8; i++) {
		if (a[5 + i] != b[5 + i])
			return -1;
		id[i] = a[5 + i];
		same += id[i] == id[0] && (id[0] == 0x00 || id[0] == 0xFF);
	}
	return same == 8 ? -1 : 0;
}

void hw_eb_addr(const uint8_t *mac, uint32_t ip)
{
#ifdef CSR_EB_ADDR_BASE
	uint64_t m = 0;
	for (int i = 0; i < 6; i++)
		m = (m << 8) | mac[i];
	eb_addr_mac_write(m);
	eb_addr_ip_write(ip);
#endif
}
uint32_t hw_bus_read(uint32_t a) { return *(volatile uint32_t *)a; }
void hw_bus_write(uint32_t a, uint32_t v) { *(volatile uint32_t *)a = v; }

/* the staging buffer: 128 kB of SDRAM above the firmware (which the BIOS loads at MAIN_RAM_BASE) */
uint8_t *hw_stage(void) { return (uint8_t *)(MAIN_RAM_BASE + (12u << 20)); }
uint32_t hw_stage_size(void) { return 128u << 10; }
/* and a pMCU image's (recover.c), 1 MB above it */
uint8_t *hw_pmcu_stage(void) { return (uint8_t *)(MAIN_RAM_BASE + (13u << 20)); }
uint32_t hw_pmcu_stage_size(void) { return 128u << 10; }

void hw_reboot(void) { ctrl_reset_write(1); }
