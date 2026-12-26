/* hw.h on a PC: a model of the board for sim_device.c.  Time is virtual (hw_delay_us advances it), so an eye scan
 * of 64 steps takes milliseconds.  The models keep only the behaviour the host tool and the firmware rely on:
 *   - the pattern RAMs (and a debug window on them: bus 0x9000_0000 + lane x 0x10_0000 + 8 x word, low then high);
 *   - the delay word's TCA6416A (U107, 0x20: one-byte commands, the register pairs, outputs 0xFF and every port an
 *     input at its power-on reset, the board's pull-downs on every port) and the MC100EP196B behind it (D0-D9, LEN
 *     transparent low and latching on its rising edge, SETMIN, SETMAX); the firmware's delay.c drives it;
 *   - an eye for each lane against the word the MC100EP196B really applies (the latched word only once the ports
 *     are outputs and LEN has latched it; D = 0 while the ports are inputs): 20 steps a bit (200 ps / 10 ps), lane 0
 *     centred at 505, lane 1 at 508, clean within +-7 steps, a few errors one step further, not locked beyond; the
 *     lag moves by one bit from one eye to the next (the flip-flop takes the neighbouring bit);
 *   - the monitor's RF switch behind U107's P16 (since 2026-11-27): the PE42540 U1402 with V2 grounded, V1 = P16's pin
 *     (an input reads 0: R1413's 10 k down), Table 5's V1 0 RF1 (channel A's tap), V1 1 RF2 (channel B's);
 *   - the pMCU: ID "DCHR", CONTROL, BAND -> BAND_DRIVEN after 1 ms, a count of every write (to prove a repeated
 *     request is not acted on twice), ALERT_LATCH write-1-to-clear (an event set by a test hook, 0x9F000108, latched
 *     again by the "pMCU" while the hook's condition 0x9F00010C holds);
 *   - a 16 MB flash (erase to 0xFF, program ANDs), a 32 MB SDRAM, a capture that fills it at once with
 *     byte i of lane L = (i * 7 + L * 101) & 0xff;
 *   - (2026-12-01) the flash's status registers (W25Q128JVSIQ: QE = 1 from the factory) and their block protection,
 *     which makes the chip ignore an erase or program touching a protected block (its data sheet 7.1.8, note 5); a
 *     golden region already written (a pattern, and a pMCU image at "golden_pmcu");
 *   - the pMCU's ways into its ROM bootloader (stm32_bl.c, at 0x51): PMCU_NRST released with PMCU_BOOT0 high and
 *     nBOOT_SEL clear (BOOT_OPT [0]), BOOT_KEY 0xB007, an empty flash (latched at power-up), and out (Go, a reset with
 *     BOOT0 low); its firmware answers at 0x31 only while it runs; BOOT_OPT (0x78) as a test sets it, [13] following
 *     CONTROL[13]; CONTROL[15] saving the CAL block, whose CAL_WDT_ARM sets CONTROL[13] at every start;
 *   - WDT_KICK's kicker (cores/wdt.py): a 60 s grace from the FPGA's reset, a 2.147 s lease a kick, STOP. */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include "../hw.h"
#include "../proto.h"
#include "../pmcu.h"
#include "../safety.h"
#include "../recover.h"
#include "../dc_crc32.h"
#include "stm32_bl.h"

#define DEPTH 10240
uint64_t vt_us;                              /* virtual time (stm32_bl.c's too) */
static uint64_t ram[2][DEPTH];
static uint32_t len_k[2], len_r[2], st_q0[2], st_s0[2], src[2];
static int running, txready = 1;
static uint64_t start_us, start_count;
static uint32_t n_starts, resets;
static uint32_t pod_ctl;
static uint64_t lag_clear_us[2], lag_restart_us[2];
static uint8_t flash[16 << 20];
static uint8_t sdram[32 << 20];
static uint64_t band_written_us;
static uint16_t band_pending;
uint32_t sim_pod_writes;                     /* exported for the test hooks */
static uint16_t sim_alert_cond;              /* a lasting condition behind ALERT_LATCH (hook 0x9F00010C) */
static uint32_t sim_alert_clears;            /* writes to ALERT_LATCH */
uint32_t sim_band_a_writes, sim_atten_max_writes, sim_unguarded_tx;
static uint8_t podreg[0x130];      /* 0x4000 + offset; 0x100-0x12D the ECP5 board's power block */
static int pod_band_now(void) { return podreg[0x5C] | podreg[0x5D] << 8; }       /* BAND_DRIVEN */
static int atten_max_now(void) { return podreg[0x10] == 127 && podreg[0x12] == 127; }
static uint32_t cap_status, cap_dma[2];
static uint64_t cap_count;
static uint32_t pps_n;

/* The TCA6416A (U107) at 0x20 and the MC100EP196B (U105) it drives (docs/INTERFACES.md 2).  Checks the firmware's
 * order: a port turned to an output before its output register was written since the expander's power-on reset is a
 * glitch (it would drive the power-up 1); LEN rising in the same byte as a D bit changes is a race (the chip's 200 ps
 * setup time).  Every register write is logged for the host tests (hw_bus_read 0x9F0002xx and 0x9F0003xx). */
static uint8_t tca_out[2], tca_pol[2], tca_cfg[2], tca_out_written;
static unsigned ep_latched;
uint32_t sim_tca_glitches, sim_tca_races, sim_tca_writes, sim_tca_misuse;
static uint32_t tca_log[64];
static uint8_t tca_pins(int p) { return tca_out[p] & (uint8_t)~tca_cfg[p]; }    /* inputs read 0: pulled low */
static unsigned ep_d(void) { return tca_pins(0) | (tca_pins(1) & 3u) << 8; }
static int mon_channel(void) { return (tca_pins(1) >> 6) & 1; }    /* U1402: V1 = P16; 0 RF1 = A, 1 RF2 = B */
static int ep_len(void) { return (tca_pins(1) >> 2) & 1; }
static unsigned ep_word(void)                       /* the word the MC100EP196B applies */
{
	if (tca_pins(1) & 0x08) return 0;               /* SETMIN */
	if (tca_pins(1) & 0x10) return 1023;            /* SETMAX */
	return ep_len() ? ep_latched : ep_d();          /* LEN high holds; low is transparent */
}
static void tca_por(void)
{
	tca_out[0] = tca_out[1] = 0xFF;
	tca_pol[0] = tca_pol[1] = 0;
	tca_cfg[0] = tca_cfg[1] = 0xFF;
	tca_out_written = 0;
	ep_latched = 0;
}
static void tca_reg_write(unsigned r, uint8_t v)
{
	unsigned d0 = ep_d();
	int len0 = ep_len();
	int p = r & 1;
	if (r == 2 || r == 3) {
		tca_out[p] = v;
		tca_out_written |= 1u << p;
	} else if (r == 4 || r == 5)
		tca_pol[p] = v;
	else if (r == 6 || r == 7) {
		if ((tca_cfg[p] & ~v) && !(tca_out_written & (1u << p)))
			sim_tca_glitches++;                     /* outputs turned on with the power-up 0xFF */
		tca_cfg[p] = v;
	}                                               /* 0, 1: the input ports, read only */
	if (ep_len() && !len0) {                        /* LEN's rising edge latches D */
		if (ep_d() != d0)
			sim_tca_races++;                        /* D moved with the edge: the old word, pessimistically */
		ep_latched = d0;
	}
	tca_log[sim_tca_writes++ % 64] = r | (uint32_t)v << 8 | (uint32_t)ep_word() << 16;   /* and the word applied */
}
static uint8_t tca_reg_read(unsigned r)
{
	int p = r & 1;
	if (r < 2) return tca_pins(p) ^ (tca_pol[p] & tca_cfg[p]);
	if (r < 4) return tca_out[p];
	if (r < 6) return tca_pol[p];
	return tca_cfg[p];
}
int hw_i2c_write1(unsigned addr7, unsigned cmd, const uint8_t *buf, unsigned n)
{
	if (addr7 != HW_DELAY_I2C_ADDR || cmd > 7) return -1;
	for (unsigned i = 0, r = cmd; i < n; i++, r ^= 1)     /* the pair: the next byte goes to the other register */
		tca_reg_write(r, buf[i]);
	vt_us += 20 + 90 * (2 + n);                         /* 100 kHz: 9 bits a byte */
	return 0;
}
int hw_i2c_read1(unsigned addr7, unsigned cmd, uint8_t *buf, unsigned n)
{
	if (addr7 != HW_DELAY_I2C_ADDR || cmd > 7) return -1;
	for (unsigned i = 0, r = cmd; i < n; i++, r ^= 1)
		buf[i] = tca_reg_read(r);
	vt_us += 30 + 90 * (3 + n);                         /* the command, a repeated start, the address again */
	return 0;
}

/* the pMCU: its firmware, its ROM bootloader (stm32_bl.c), or held in reset */
enum { PM_APP = 0, PM_BL = 1, PM_RESET = 2, PM_HUNG = 3 };
static int pm_mode, pm_boot0, pm_empty;
/* the pMCU's own firmware stops: so does its PLL, the DCU's reference.  The block RAMs on that clock must be shut (README
 * section 20) */
static int mem_shut, sim_clock_lost_open;
static void refclk_stops(void) { if (pm_mode == PM_APP && !mem_shut) sim_clock_lost_open++; }
static uint64_t pm_nrst_low_us, pm_release_us;
static uint8_t cal_flash[0x80];              /* the pMCU's CAL page as saved */
uint32_t sim_nrst_pulses, sim_resets_waiting, sim_key_entries, sim_app_starts, sim_pin_entries;
uint32_t sim_nrst_low_us, sim_boot0_hold_us;  /* the last pulse's length; BOOT0 high after the last release */
static uint32_t sim_crc_len = 0;
static int pm_waiting(void) { return ((podreg[0x78] >> 4) & 0xF) == 1; }
static void pmcu_app_start(void)
{
	pm_mode = PM_APP;
	memcpy(podreg + 0x80, cal_flash, sizeof(cal_flash));
	uint16_t c = 0x0706 | ((cal_flash[0x28] | cal_flash[0x29] << 8) == 0x0001 ? 0x2000 : 0);   /* CAL_WDT_ARM */
	podreg[0x08] = c & 0xff; podreg[0x09] = c >> 8;
	sim_app_starts++;
}
static void pmcu_boot(void)                  /* the chip leaves reset: RM0444 2.5's choice, with the empty check */
{
	if (pm_empty || !blm_flash_valid() || (!(podreg[0x78] & 1) && pm_boot0)) {
		pm_mode = PM_BL;
		blm_enter();
		if (pm_boot0) sim_pin_entries++;
	} else
		pmcu_app_start();
}
void sim_blm_go(void) { if (blm_flash_valid()) pmcu_app_start(); }
void sim_blm_timeout(void) { pmcu_boot(); }
void hw_pmcu_boot0(int on)
{
	if (pm_boot0 && !on && pm_release_us)
		sim_boot0_hold_us = (uint32_t)(vt_us - pm_release_us);
	pm_boot0 = on;
}
int hw_i2c_raw_write(unsigned addr7, const uint8_t *buf, unsigned n)
{
	vt_us += 20 + 90 * (1 + n);
	if (addr7 != BL_I2C_ADDR || pm_mode != PM_BL) return -1;
	return blm_write(buf, n);
}
int hw_i2c_raw_read(unsigned addr7, uint8_t *buf, unsigned n)
{
	vt_us += 20 + 90 * (1 + n);
	if (addr7 != BL_I2C_ADDR || pm_mode != PM_BL) return -1;
	return blm_read(buf, n);
}

/* the flash's status registers and their protection (W25Q128JV 7.1, 7.1.8, 7.1.9) */
static uint8_t f_sr1 = 0x00, f_sr2 = 0x02, f_sr3 = 0x60;   /* unprotected; QE 1 and 25 % drive from the factory ("IQ") */
uint32_t sim_sr_writes, sim_flash_op_result;
static void prot_range(uint32_t *lo, uint32_t *hi)          /* the protected [lo, hi) */
{
	unsigned bp = (f_sr1 >> 2) & 7, tb = (f_sr1 >> 5) & 1, sec = (f_sr1 >> 6) & 1, cmp = (f_sr2 >> 6) & 1;
	uint32_t size = bp == 0 ? 0 : bp == 7 ? 0x1000000u : sec ? (bp >= 4 ? 0x8000u : 0x1000u << (bp - 1))
	                                                          : 0x40000u << (bp - 1);
	uint32_t a = tb ? 0 : 0x1000000u - size, b = tb ? size : 0x1000000u;
	if (size == 0x1000000u) { a = 0; b = 0x1000000u; }
	if (cmp) {                                              /* the complement */
		if (size == 0) { a = 0; b = 0x1000000u; }
		else if (size == 0x1000000u) { a = b = 0; }
		else if (tb) { a = size; b = 0x1000000u; }
		else { b = a; a = 0; }
	}
	*lo = a; *hi = b;
}
static int prot_hit(uint32_t a, uint32_t e)
{
	uint32_t lo, hi;
	prot_range(&lo, &hi);
	return lo < hi && a < hi && e > lo;
}
int hw_flash_uid(uint8_t id[8])                             /* SIM_FLASH_UID: the number in hex; none: the chip does not answer */
{
	const char *e = getenv("SIM_FLASH_UID");
	if (!e) return -1;
	unsigned long long v = strtoull(e, NULL, 16);
	for (int i = 0; i < 8; i++) id[i] = (uint8_t)(v >> (56 - 8 * i));
	return 0;
}
int hw_flash_sr_read(unsigned n, uint8_t *v)
{
	if (n < 1 || n > 3) return -1;
	*v = n == 1 ? f_sr1 : n == 2 ? f_sr2 : f_sr3;
	return 0;
}
int hw_flash_sr_write(unsigned n, uint8_t v)
{
	if (n < 1 || n > 3) return -1;
	vt_us += 10000;                                        /* tW */
	if (f_sr2 & 0x01) return 0;                            /* SRL: the chip ignores it (the read-back shows it) */
	sim_sr_writes++;
	if (n == 1) f_sr1 = (f_sr1 & 0x03) | (v & 0xFC);
	else if (n == 2) f_sr2 = (uint8_t)((f_sr2 & 0x38) | (v & 0x7B));   /* LB3-1 are OTP: they only ever set */
	else f_sr3 = (f_sr3 & 0x9B) | (v & 0x64);
	return 0;
}

/* the golden region as a release leaves it: a pattern, and a pMCU image with its header at "golden_pmcu" */
static uint32_t golden_img_len = 6000;
static void golden_fill(void)
{
	for (uint32_t i = 0xE00000; i < 0x1000000; i++)
		flash[i] = (uint8_t)(i * 13 + 7);
	uint8_t *g = flash + 0xFC0000;
	memset(g, 0xFF, 0x20000);
	uint8_t *im = g + PMCU_IMG_HDR;
	for (uint32_t i = 0; i < golden_img_len; i++)
		im[i] = (uint8_t)(i * 29 + 3);
	static const uint8_t vec[8] = {0x00, 0x90, 0x00, 0x20, 0xC1, 0x00, 0x00, 0x08};   /* SP 0x20009000, PC 0x080000C1 */
	memcpy(im, vec, 8);
	struct pmcu_img_hdr h = {PMCU_IMG_MAGIC, golden_img_len, dc_crc32(0, im, golden_img_len), 0};
	memcpy(g, &h, sizeof(h));
}

/* the kicker (cores/wdt.py) */
static uint64_t wdt_reset_us, wdt_kick_us;
static int wdt_kicked, wdt_stopped;
static uint32_t wdt_leases;
void hw_wdt_kick(void) { wdt_kick_us = vt_us; wdt_kicked = 1; wdt_leases++; }
void hw_wdt_stop(void) { wdt_stopped = 1; }
uint32_t hw_wdt_status(void)
{
	int tog = !wdt_stopped && (wdt_kicked ? vt_us - wdt_kick_us < 2147000 : vt_us - wdt_reset_us < 60000000);
	return (tog ? (uint32_t)((vt_us / 125000) & 1) : 0) | (tog ? 2u : 0) | (wdt_kicked ? 0 : 4u) |
	       (wdt_stopped ? 8u : 0) | (wdt_leases & 0xffff) << 16;
}

void sim_init(void)
{
	tca_por();
	memset(flash, 0xff, sizeof(flash));
	golden_fill();
	/* the pMCU's flash: a 46 kB image (its vector table, then a pattern), its CAL page a pattern of its own */
	memset(blm_flash, 0xFF, sizeof(blm_flash));
	for (uint32_t i = 8; i < 46608; i++)
		blm_flash[i] = (uint8_t)(i * 7 + 1);
	static const uint8_t vec[8] = {0x00, 0x90, 0x00, 0x20, 0xC1, 0x00, 0x00, 0x08};
	memcpy(blm_flash, vec, 8);
	for (uint32_t i = 63 * BLM_PAGE; i < BLM_FLASH_SIZE; i++)
		blm_flash[i] = 0xCA;
	memset(podreg, 0, sizeof(podreg));
	uint32_t id = 0x44434852u;
	memcpy(podreg + 0x00, &id, 4);
	podreg[0x04] = 0x02; podreg[0x05] = 0x00;          /* firmware 0.2 */
	podreg[0x08] = 0x06; podreg[0x09] = 0x03;          /* CONTROL resets to 0x0306 */
	podreg[0x06] = 0x07;                               /* STATUS: PLL locked, reference present, VIO good */
	podreg[0x5A] = 0x0E; podreg[0x5C] = 0x0E;          /* BAND power-on 0x000E */
	podreg[0x08] = 0x06; podreg[0x09] = 0x07;          /* the ECP5 board's CONTROL default 0x0706 ([10] ALERT on USB) */
	podreg[0x78] = 0x06;                               /* BOOT_OPT: nBOOT_SEL 0 (written long ago), READY */
	pm_mode = PM_APP;
	/* the power block: on the drone, 7200 mW allowed, rails at their nominal voltages */
	static const uint16_t pw[8] = {2, 0, 7200, 7200, 0, 0, 0, 0};
	static const int16_t mv[7] = {15800, 0, 1200, 1200, 2500, 5000, 3300};
	static const int16_t ma[7] = {820, 0, 412, 96, 150, 1730, 41};
	for (int i = 0; i < 8; i++) { podreg[0x100 + 2 * i] = pw[i] & 0xff; podreg[0x101 + 2 * i] = pw[i] >> 8; }
	for (int i = 0; i < 7; i++) {
		podreg[0x110 + 2 * i] = mv[i] & 0xff; podreg[0x111 + 2 * i] = (uint16_t)mv[i] >> 8;
		podreg[0x120 + 2 * i] = ma[i] & 0xff; podreg[0x121 + 2 * i] = (uint16_t)ma[i] >> 8;
	}
}

uint32_t hw_us(void) { return (uint32_t)vt_us; }
void hw_delay_us(uint32_t us) { vt_us += us; }
uint32_t hw_uptime_s(void) { return (uint32_t)(vt_us / 1000000); }
uint32_t hw_linerate_mbps(void) { return 5000; }
uint32_t hw_refclk_khz(void) { return 312500; }
uint32_t hw_pattern_depth(void) { return DEPTH; }
uint32_t hw_capture_fifo(void) { return 2048; }
uint32_t hw_sys_clk_hz(void) { return 62500000; }
int hw_is_25f(void) { return 0; }
const char *hw_ident(void) { return "DroneChirp-ECP5 45F 5g gateware (PC SIMULATION, firmware/sim)"; }

/* the memories open while the TX is ready; [0x600] damages: bits to flip at the place set by [0x604] (lane or 2 = the NCO
 * tables << 16 | word); [0x608] 1: the TX PLL lost lock while they were read; [0x60C] counts the times that the firmware
 * stopped the DCU's reference with them open */
static uint32_t nco_ram[1024], hurt_at;
static int mem_suspect;
static void __attribute__((constructor)) nco_from_bitstream(void)
{
	for (int k = 0; k < 1024; k++)
		nco_ram[k] = ((uint32_t)lround(8191 * cos(2 * M_PI * k / 1024)) & 0x3fff) |
		             ((uint32_t)lround(8191 * sin(2 * M_PI * k / 1024)) & 0x3fff) << 14;
}
int hw_nco_built(void) { return 1; }
uint32_t hw_nco_read(uint32_t k) { return nco_ram[k & 1023]; }
void hw_nco_write(uint32_t k, uint32_t v) { nco_ram[k & 1023] = v & 0xfffffff; }
void hw_mem_suspect_clear(void) { mem_suspect = 0; }
uint32_t hw_dcu_status(void)
{
	return (txready ? 0x40007 : 0x10010) | (uint32_t)(txready && !mem_shut) << 13 | (uint32_t)mem_suspect << 14;
}
uint32_t hw_dcu_resets(void) { return resets; }
void hw_dcu_restart(void) { resets++; running = 0; mem_shut = 0; }
void hw_mem_shut(int on) { mem_shut = on; }
void hw_dcu_rx_restart(unsigned mask) { (void)mask; }
int hw_dcu_sci(int write, unsigned sel, unsigned adr, unsigned data, uint8_t *out)
{
	static uint8_t sci[3][64];
	if (sel > 2 || adr > 63) return -1;
	if (write) sci[sel][adr] = data;
	*out = sci[sel][adr];
	return 0;
}

void hw_pat_write(int lane, uint32_t addr, uint64_t w) { if (addr < DEPTH) ram[lane][addr] = w & 0xFFFFFFFFFFull; }
uint64_t hw_pat_read(int lane, uint32_t addr) { return addr < DEPTH ? ram[lane][addr] : 0; }
void hw_lane_length(int lane, uint32_t k, uint32_t r) { len_k[lane] = k; len_r[lane] = r; }
void hw_lane_start(int lane, uint32_t q0, uint32_t s0) { st_q0[lane] = q0; st_s0[lane] = s0; }
void hw_lane_source(int lane, unsigned source, unsigned prbs, unsigned txpol, unsigned rxpol)
{ (void)prbs; (void)txpol; (void)rxpol; src[lane] = source; }
void hw_lane_fixed(int lane, uint64_t w) { (void)lane; (void)w; }
void hw_lag(int lane, int restart, int clear)
{
	if (restart) lag_restart_us[lane] = vt_us;
	if (clear) lag_clear_us[lane] = vt_us;
}

static uint64_t count_now(void) { return vt_us * 125; }
void hw_start(unsigned mode, uint64_t target)
{
	(void)target;
	/* mode 1/2: the next PPS (on the second, virtual); 0: now; 3: at target (taken as now here) */
	uint64_t t = vt_us;
	if (mode == 1 || mode == 2)
		t = (vt_us / 1000000 + 1) * 1000000;
	start_us = t;
	start_count = t * 125;
	running = 1;
	n_starts++;
}
void hw_stop(void) { running = 0; }
void hw_pps_control(unsigned clear, unsigned falling) { (void)falling; if (clear) pps_n = 0; }

/* the eye model */
static void eye(int lane, unsigned d, int *locked, uint32_t *err_per_ms, int *lag)
{
	int c = lane ? 508 : 505, P = 20, w = 7;
	int x = (int)d - c;
	int k = (x >= 0 ? (x + P / 2) / P : -((-x + P / 2 - 1) / P));
	int ph = x - k * P;                      /* -10 .. 9 */
	int a = ph < 0 ? -ph : ph;
	*lag = 520 + lane * 37 + k;
	if (a <= w) { *locked = 1; *err_per_ms = 0; }
	else if (a == w + 1) { *locked = 1; *err_per_ms = 1000; }
	else { *locked = 0; *err_per_ms = 0; }
}

int hw_snapshot(struct hw_snapshot *s)
{
	memset(s, 0, sizeof(*s));
	s->count = count_now();
	s->start_count = start_count;
	s->n_starts = n_starts;
	s->start_state = running ? 6 : 0;
	for (int ln = 0; ln < 2; ln++) {
		uint32_t n = 40 * len_k[ln] + len_r[ln];
		uint64_t words = running && vt_us > start_us ? (vt_us - start_us) * 125 : 0;
		uint32_t p0 = 40 * st_q0[ln] + st_s0[ln];
		s->lane[ln].pos = (n ? (uint32_t)((p0 + 40 * words) % n) : 0) | (running ? 1u << 20 : 0);
		int locked, lag; uint32_t epm;
		eye(ln, ep_word(), &locked, &epm, &lag);
		int tx_on = pod_ctl & 1;
		int searching = vt_us - lag_restart_us[ln] < 80;       /* ~80 us to find the lag */
		if (locked && tx_on && !searching && !(pod_ctl & 4)) {
			uint64_t since = vt_us - (lag_clear_us[ln] > lag_restart_us[ln] + 80 ? lag_clear_us[ln] : lag_restart_us[ln] + 80);
			s->lane[ln].lag = (uint32_t)lag | (2u << 16);
			s->lane[ln].bits = since * 125 * 40;
			s->lane[ln].errors = since * epm / 1000;
			s->lane[ln].errwords = (uint32_t)s->lane[ln].errors;
		} else
			s->lane[ln].lag = (uint32_t)lag | (1u << 16);
	}
	for (int i = 0; i < 2; i++) {            /* a PPS each virtual second, the F9P's 1234 cycles later */
		uint64_t sec = vt_us / 1000000;
		uint64_t ec = sec * 125000000ull + (i ? 1234 : 0);
		s->pps[i].edge = (ec << 2) | (i ? 3 : 2);
		s->pps[i].interval = sec ? 500000000ull : 0;
		s->pps[i].n = (uint32_t)sec;
		s->pps[i].det = ec + 6;
		s->pps[i].level = (vt_us % 1000000) < 100000;
		uint32_t n0 = 40 * len_k[0] + len_r[0], n1 = 40 * len_k[1] + len_r[1];
		uint64_t w = running && ec + 6 > start_count ? (ec + 6 - start_count) : 0;
		s->pps[i].pos0 = (n0 ? (uint32_t)((40 * st_q0[0] + st_s0[0] + 40 * w) % n0) : 0) | (running ? 1u << 20 : 0);
		s->pps[i].pos1 = (n1 ? (uint32_t)((40 * st_q0[1] + st_s0[1] + 40 * w) % n1) : 0) | (running ? 1u << 20 : 0);
	}
	return 0;
}

void hw_pod_set(int tx_en, int force, int rx_sel, int gnss_en)
{
	pod_ctl = (tx_en & 1) | (force & 1) << 1 | (rx_sel & 1) << 2 | (gnss_en & 1) << 3;
}
uint32_t hw_pod_control(void) { return pod_ctl; }
uint32_t hw_pod_status(void) { return (pod_ctl & 1) && txready; }   /* [0] TX_EN (ALERT_N: pmcu.c's poll) */

/* hw_delay_*: the firmware's own delay.c, over hw_i2c_write1/hw_i2c_read1 and the TCA6416A model above */
uint32_t hw_freq_dp(void) { return 125000000; }
uint32_t hw_freq_refclk(void) { return 312500000 / 16; }
uint32_t hw_freq_eth_rx(void) { return 125000000; }

int hw_i2c_read(unsigned addr7, unsigned sub, uint8_t *buf, unsigned n)
{
	if (addr7 == HW_DELAY_I2C_ADDR) { sim_tca_misuse++; return -1; }   /* a two-byte sub-address to the expander */
	if (addr7 != 0x31 || pm_mode != PM_APP || sub < 0x4000 || sub + n > 0x4000 + sizeof(podreg)) { vt_us += 30; return -1; }
	podreg[0x79] = (uint8_t)((podreg[0x79] & ~0x20) | (podreg[0x09] & 0x20));   /* BOOT_OPT[13] = CONTROL[13] */
	if (band_written_us && vt_us - band_written_us >= 1000) {   /* the switches have moved */
		podreg[0x5C] = band_pending & 0xff; podreg[0x5D] = band_pending >> 8;
		band_written_us = 0;
	}
	memcpy(buf, podreg + (sub - 0x4000), n);
	vt_us += 50 + 25 * n;                                       /* ~100 kHz */
	return 0;
}
int hw_i2c_write(unsigned addr7, unsigned sub, const uint8_t *buf, unsigned n)
{
	if (addr7 == HW_DELAY_I2C_ADDR) { sim_tca_misuse++; return -1; }
	if (addr7 != 0x31 || pm_mode != PM_APP || sub < 0x4000 || sub + n > 0x4100) { vt_us += 30; return -1; }   /* (0x41xx: read-only) */
	if (sub == 0x4000 + POD_BOOT_KEY && n == 2 && (buf[0] | buf[1] << 8) == POD_BOOT_KEY_ROM) {
		if (pm_waiting()) sim_resets_waiting++;
		refclk_stops();
		pm_mode = PM_BL;                                        /* the firmware jumps to its ROM */
		blm_enter();
		sim_key_entries++;
		vt_us += 50 + 25 * n;
		return 0;
	}
	uint16_t latch = podreg[0x1A] | podreg[0x1B] << 8;
	memcpy(podreg + (sub - 0x4000), buf, n);
	if (sub <= 0x401A && sub + n >= 0x401C) {                   /* ALERT_LATCH: write 1 to clear */
		uint16_t w = podreg[0x1A] | podreg[0x1B] << 8;
		latch &= (uint16_t)~w;
		latch |= sim_alert_cond;                                /* a condition that lasts is latched again */
		podreg[0x1A] = latch & 0xff; podreg[0x1B] = latch >> 8;
		sim_alert_clears++;
	}
	if (sub == 0x4000 + 0x5A) {
		band_pending = buf[0] | (n > 1 ? buf[1] << 8 : 0); band_written_us = vt_us;
		if (band_pending == 0) sim_band_a_writes++;
	}
	if (sub <= 0x4009 && sub + n >= 0x400A && (podreg[0x09] & 0x80)) {   /* CONTROL[15]: save the CAL block */
		memcpy(cal_flash, podreg + 0x80, sizeof(cal_flash));
		podreg[0x09] &= 0x7F;
		vt_us += 30000;
	}
	if ((sub == 0x4010 || sub == 0x4012) && n == 2 && (buf[0] | buf[1] << 8) == 127) sim_atten_max_writes++;
	if (sub == 0x4008 && n == 2 && (buf[0] & 1) && !(pod_band_now() == 0 && atten_max_now())) sim_unguarded_tx++;
	sim_pod_writes++;
	vt_us += 50 + 25 * n;
	return 0;
}

static uint32_t ddc_dt[2], ddc_en;
int hw_ddc(unsigned enable, unsigned shift, uint32_t d0, uint32_t d1) { (void)shift; ddc_en = enable; ddc_dt[0] = d0; ddc_dt[1] = d1; return 0; }
void hw_capture_arm(unsigned lanes, unsigned decim, unsigned trigger, unsigned source, uint32_t words, uint64_t target,
                    uint32_t base0, uint32_t base1)
{
	(void)decim; (void)target; (void)source;
	uint32_t bytes = words * 5;
	for (int ln = 0; ln < 2; ln++) {
		cap_dma[ln] = 0;
		if (!(lanes & (1u << ln))) continue;
		uint8_t *b = sdram + (ln ? base1 : base0);
		for (uint32_t i = 0; i < bytes; i++)
			b[i] = (uint8_t)(i * 7 + ln * 101);
		cap_dma[ln] = bytes / 2;
	}
	cap_count = trigger == 0 ? count_now() : (vt_us / 1000000 + 1) * 125000000ull;
	cap_status = 0x4 | 0x300;
}
void hw_capture_abort(void) { cap_status = 0x300; }
uint32_t hw_capture_status(void) { return cap_status; }
uint64_t hw_capture_start_count(void) { return cap_count; }
uint32_t hw_capture_dma(int lane) { return cap_dma[lane]; }
const uint8_t *hw_sdram(uint32_t off) { return sdram + off; }
uint32_t hw_sdram_capture_offset(void) { return 16u << 20; }
uint32_t hw_sdram_capture_bytes(void) { return 8u << 20; }

/* the map: soc.py FLASH (tools/test_dctx_ecp5.py checks that the two agree) */
uint32_t hw_flash_offset(const char *w)
{
	if (!strcmp(w, "bitstream")) return 0x000000;
	if (!strcmp(w, "pmcu")) return 0x2C0000;
	if (!strcmp(w, "config")) return 0x2F0000;
	if (!strcmp(w, "patterns")) return 0x300000;
	if (!strcmp(w, "golden")) return 0xE00000;
	if (!strcmp(w, "golden_firmware")) return 0xF80000;
	if (!strcmp(w, "golden_pmcu")) return 0xFC0000;
	if (!strcmp(w, "jump")) return 0xFFFF00;
	return 0x200000;
}
int hw_flash_read(uint32_t off, void *buf, uint32_t n)
{
	if (off > sizeof(flash) || n > sizeof(flash) - off) return -1;
	memcpy(buf, flash + off, n);
	return 0;
}
/* as the SoC's: the guard (safety.c), whole 64 kB blocks erased, a write verified (liblitespi reads it back); the
 * chip itself ignores a command that touches a protected block */
int hw_flash_erase(uint32_t off, uint32_t n)
{
	if (!flash_writable(off, n)) return -1;
	uint32_t a = off & ~0xffffu, e = ((off + n - 1) | 0xffffu) + 1;
	if (!flash_writable(a, e - a)) return -1;
	for (uint32_t b = a; b < e; b += 0x10000) {
		if (!prot_hit(b, b + 0x10000))
			memset(flash + b, 0xff, 0x10000);
		vt_us += 150000;                     /* W25Q128JV 64 kB block erase, 150 ms typical */
	}
	return 0;
}
int hw_flash_write(uint32_t off, const void *buf, uint32_t n)
{
	const uint8_t *b = buf;
	if (!flash_writable(off, n)) return -1;
	if (!prot_hit(off, off + n))
		for (uint32_t i = 0; i < n; i++)
			flash[off + i] &= b[i];
	vt_us += n / 256 * 700;
	return memcmp(flash + off, b, n) ? -1 : 0;
}

void hw_eb_addr(const uint8_t *mac, uint32_t ip) { (void)mac; (void)ip; }
uint32_t hw_bus_read(uint32_t a)
{
	if (a == 0x9F000000u) return sim_pod_writes;
	if (a == 0x9F000004u) return sim_band_a_writes;
	if (a == 0x9F000008u) return sim_atten_max_writes;
	if (a == 0x9F00000Cu) return sim_unguarded_tx;        /* CONTROL[0] set while not on row A at full attenuation */
	/* the delay word's expander and chip: [0x200] outputs and configuration, [0x204] the pins and the word the
	 * MC100EP196B applies, then the glitch, race, register-write and wrong-protocol counts; [0x300 + 4 i] the
	 * register write i (mod 64): register | value << 8 | the word the chip applies after it << 16 */
	if (a == 0x9F000200u) return tca_out[0] | tca_out[1] << 8 | tca_cfg[0] << 16 | (uint32_t)tca_cfg[1] << 24;
	if (a == 0x9F000204u) return tca_pins(0) | tca_pins(1) << 8 | ep_word() << 16;
	if (a == 0x9F000208u) return sim_tca_glitches;
	if (a == 0x9F00020Cu) return sim_tca_races;
	if (a == 0x9F000210u) return sim_tca_writes;
	if (a == 0x9F000214u) return sim_tca_misuse;
	if (a == 0x9F000218u) return mon_channel();      /* the monitor switch's channel: 0 A (RF1), 1 B (RF2) */
	/* the flash (2026-12-01): [0x400] CRC-32 of the golden region; [0x404] SR1 | SR2 << 8 | SR3 << 16; [0x408] the
	 * status-register writes; [0x41C] the result of the erase/write asked at 0x418 */
	if (a == 0x9F000400u) return dc_crc32(0, flash + 0xE00000, 0x200000);
	if (a == 0x9F000404u) return f_sr1 | f_sr2 << 8 | (uint32_t)f_sr3 << 16;
	if (a == 0x9F000408u) return sim_sr_writes;
	if (a == 0x9F00041Cu) return sim_flash_op_result;
	/* the pMCU and its bootloader: [0x500] NRST pulses, [0x504] its mode (0 firmware, 1 ROM, 2 reset, 3 hung),
	 * [0x50C] resets or BOOT_KEYs while BOOT_OPT said WAITING, [0x510..] the bootloader model's counts, [0x540] the
	 * CRC-32 of its flash's first n bytes (n written there) */
	if (a == 0x9F000500u) return sim_nrst_pulses;
	if (a == 0x9F000504u) return (uint32_t)pm_mode;
	if (a == 0x9F00050Cu) return sim_resets_waiting;
	if (a == 0x9F000510u) return blm.proto_errors;
	if (a == 0x9F000514u) return blm.nacks;
	if (a == 0x9F000518u) return blm.busy;
	if (a == 0x9F00051Cu) return blm.timeouts;
	if (a == 0x9F000520u) return blm.cal_touched;
	if (a == 0x9F000524u) return sim_boot0_hold_us;
	if (a == 0x9F000528u) return sim_nrst_low_us;
	if (a == 0x9F00052Cu) return sim_key_entries;
	if (a == 0x9F000530u) return blm.overreads;
	if (a == 0x9F000534u) return sim_app_starts;
	if (a == 0x9F000538u) return sim_pin_entries;
	if (a == 0x9F00053Cu) return blm.long_stretch;
	if (a == 0x9F00060Cu) return sim_clock_lost_open;
	if (a == 0x9F000540u) return dc_crc32(0, blm_flash, sim_crc_len < BLM_FLASH_SIZE ? sim_crc_len : BLM_FLASH_SIZE);
	if (a == 0x9F000544u) return blm.erased_pages;
	if (a == 0x9F000548u) return blm.gos;
	if (a == 0x9F000110u) return sim_alert_clears;   /* writes to the pMCU's ALERT_LATCH */
	if (a == 0x9F000114u) return podreg[0x1A] | podreg[0x1B] << 8;
	if ((a & 0xFFFFFF00u) == 0x9F000300u) return tca_log[(a >> 2) & 63];
	if ((a & 0xF0000000u) == 0x90000000u) {          /* debug window on the pattern RAMs */
		int lane = (a >> 20) & 1;
		uint32_t w = (a & 0xFFFFF) >> 3;
		uint64_t v = w < DEPTH ? ram[lane][w] : 0;
		return (a & 4) ? (uint32_t)(v >> 32) : (uint32_t)v;
	}
	return 0;
}
void clocks_poll(void);
static uint32_t sim_flash_op_off, sim_flash_op_n;
void hw_bus_write(uint32_t a, uint32_t v)
{
	/* the flash (2026-12-01): [0x404] set SR1/SR2/SR3 as JTAG would (no write counted); [0x410] offset, [0x414]
	 * length, [0x418] 1 erase or 2 write that many zero bytes through hw_flash_erase/write, the result at [0x41C];
	 * [0x420] the FPGA reloads: the kicker starts its grace again */
	if (a == 0x9F000404u) { f_sr1 = v & 0xFF; f_sr2 = (v >> 8) & 0xFF; f_sr3 = (v >> 16) & 0xFF; }
	if (a == 0x9F000410u) sim_flash_op_off = v;
	if (a == 0x9F000414u) sim_flash_op_n = v;
	if (a == 0x9F000418u) {
		static uint8_t zeros[0x20000];
		if (v == 1) sim_flash_op_result = (uint32_t)hw_flash_erase(sim_flash_op_off, sim_flash_op_n);
		else sim_flash_op_result = sim_flash_op_n > sizeof(zeros) ? 0xEEEEEEEEu :
		                           (uint32_t)hw_flash_write(sim_flash_op_off, zeros, sim_flash_op_n);
	}
	if (a == 0x9F000600u) {
		if (hurt_at >> 16 == 2) nco_ram[hurt_at & 1023] ^= v;
		else ram[(hurt_at >> 16) & 1][hurt_at & 0xffff] ^= v;
	}
	if (a == 0x9F000604u) hurt_at = v;
	if (a == 0x9F000608u) mem_suspect = v & 1;
	if (a == 0x9F000420u) { wdt_reset_us = vt_us; wdt_kicked = wdt_stopped = 0; }
	/* the pMCU: [0x500] BOOT_OPT's value; [0x504] its mode: 0 its firmware runs, 3 hung (it answers nothing);
	 * [0x508] blank: its flash erased, the empty check latched, the ROM bootloader running, as at power-up;
	 * [0x50C] the bootloader's protocol version (0x12, 0x11); [0x540] n for the CRC at [0x540] */
	if (a == 0x9F000500u) { podreg[0x78] = v & 0xff; podreg[0x79] = (v >> 8) & 0xff; }
	if (a == 0x9F000504u) {
		if (v == PM_HUNG) pm_mode = PM_HUNG;
		else if (v == PM_APP) { pm_empty = 0; pmcu_app_start(); }
	}
	if (a == 0x9F000508u) {
		memset(blm_flash, 0xFF, sizeof(blm_flash));
		pm_empty = 1;
		pm_mode = PM_BL;
		blm_enter();
	}
	if (a == 0x9F00050Cu) blm_version = (int)v;
	if (a == 0x9F000540u) sim_crc_len = v;
	if (a == 0x9F000104u)                            /* test hook: the expander's power-on reset (+3V3_DLY cycled) */
		tca_por();
	if (a == 0x9F000108u) {                          /* test hook: the pMCU latches events v (STATUS positions) */
		podreg[0x1A] |= v & 0xff; podreg[0x1B] |= (v >> 8) & 0xff;
	}
	if (a == 0x9F00010Cu) {                          /* test hook: a lasting condition, latched again after a clear */
		sim_alert_cond = (uint16_t)v;
		podreg[0x1A] |= v & 0xff; podreg[0x1B] |= (v >> 8) & 0xff;
	}
	if (a == 0x9F000100u)                            /* test hook: let v us of virtual time pass, the main loop's */
		for (uint32_t t = 0; t < v; t += 100000) {  /* clock poll running every 100 ms of it */
			vt_us += v - t < 100000 ? v - t : 100000;
			clocks_poll();
			pod_alert_poll();                    /* and the pMCU's alerts (pmcu.c), every 100 ms too */
			pod_power_poll();
			wdt_service();                       /* and the watchdog's lease (safety.c) */
		}
}

/* The clock meters: every clock at its nominal rate, REF_MON 20 ppb fast against the PPS (both PPS present) */
const char *const hw_clock_names[CLK_N] = {"clk25", "dp", "p2c", "ref_mon", "rx0", "rx1", "mon_rx", "eth_rx"};
static unsigned clk_pps_sel;
static uint32_t trig_ctl = 125u << 16;
void hw_clocks(struct hw_clocks *c)
{
	static const uint32_t nominal[CLK_N] = {25000000, 125000000, 312500000, 10000000, 250000000, 250000000,
	                                        250000000, 125000000};
	static const uint16_t scale[CLK_N] = {1, 1, 16, 1, 16, 16, 16, 1};
	memset(c, 0, sizeof(*c));
	uint64_t secs = vt_us / 1000000;
	for (int i = 0; i < CLK_N; i++) {
		struct hw_clock *r = &c->c[i];
		r->built = r->present = 1;
		r->scale = scale[i];
		r->nominal_hz = nominal[i];
		uint32_t counts = i == CLK_CLK25 ? 62500000u : nominal[i] / scale[i];
		r->gate = secs ? counts : 0;
		r->pps = secs ? counts : 0;
		r->pps_total = (uint32_t)(secs * counts);
		if (i == CLK_REF_MON) {                      /* 10 MHz x (1 + 20e-9): 0.2 counts a second */
			r->pps_total = (uint32_t)(secs * 10000000ull + secs / 5);
			r->pps = secs ? (uint32_t)(r->pps_total - ((secs - 1) * 10000000ull + (secs - 1) / 5)) : 0;
		}
	}
	c->pps_present = secs ? 3 : 0;
	c->pps_sys[0] = c->pps_sys[1] = secs ? 62500000u : 0;
	c->seq = (uint32_t)(secs & 0xff) | (uint32_t)(secs & 0xff) << 8;
	c->pps_sel = clk_pps_sel;
}
void hw_clocks_pps_select(unsigned sel) { clk_pps_sel = sel & 1; }
int hw_trig(unsigned source, unsigned invert, unsigned level, unsigned width)
{
	trig_ctl = (source & 7) | (level & 1) << 4 | (invert & 1) << 5 | (trig_ctl & (1u << 6)) | (width & 0xffff) << 16;
	return 0;
}
uint32_t hw_trig_control(void) { return trig_ctl; }
void hw_trig_eyescan(int on) { trig_ctl = (trig_ctl & ~(1u << 6)) | (on ? 1u << 6 : 0); }

/* The monitor: the record of the gateware's processing in floating point, with a boxcar of 10 words instead of the
 * CIC (linear, so a delay and a gain of the input come out exactly in the line ratio).  The monitor sampler's
 * stream is lane `lane`'s pattern, delayed by 1200 bits (240 ns: three baseband samples) at half the amplitude. */
static int mon_rom_v[40][16];
static unsigned mon_src, mon_lane, mon_done_f;
static uint32_t mon_P, mon_M, mon_dth;
static double mon_acc[1024][2];
#include <math.h>
int hw_mon_built(void) { return 1; }
void hw_mon_rom(unsigned g, unsigned e, int v) { if (g < 40 && e < 16) mon_rom_v[g][e] = v; }
void hw_mon_config(unsigned source, unsigned invert, unsigned lane, unsigned shift, unsigned mon_sel,
                   uint32_t period_words, uint32_t periods, uint32_t dtheta, int csum_i, int csum_q)
{
	(void)invert; (void)shift; (void)csum_i; (void)csum_q;
	mon_src = source; mon_lane = lane; mon_P = period_words; mon_M = periods; mon_dth = dtheta;
	mon_done_f = 0;
	hw_mon_sel(mon_sel);                     /* as the SoC's: the switch is U107's P16 */
}
static int pat_bit(int lane, uint32_t n) { return (int)((ram[lane][n / 40] >> (n % 40)) & 1); }
void hw_mon_start(void)
{
	uint32_t P = mon_P, N = 40 * P, L = P / 10;
	int lane = mon_src == 4 ? 1 : mon_src == 3 ? 0 : (int)mon_lane;
	uint32_t delay = mon_src == 0 ? 1200 : 0;
	double gain = mon_src == 0 ? 0.5 : 1.0;
	if (40 * len_k[lane] + len_r[lane] != N || L > 1024) { mon_done_f = 1; memset(mon_acc, 0, sizeof(mon_acc)); return; }
	memset(mon_acc, 0, sizeof(mon_acc));
	for (uint32_t c = 0; c < P; c++) {
		double pi = 0, pq = 0;
		for (int i = 0; i < 80; i++) {
			uint32_t n = (40 * (c + P - 1) + i + N - delay) % N;
			int x = 2 * pat_bit(lane, n) - 1;
			pi += x * mon_rom_v[i / 4][1 << (i % 4)];
			pq += x * mon_rom_v[20 + i / 4][1 << (i % 4)];
		}
		double th = 2 * M_PI * (double)(uint32_t)(c * mon_dth) / 4294967296.0;
		mon_acc[c / 10][0] += gain * mon_M * (pi * cos(th) + pq * sin(th));
		mon_acc[c / 10][1] += gain * mon_M * (pq * cos(th) - pi * sin(th));
	}
	mon_done_f = 1;
}
void hw_mon_stop(void) {}
uint32_t hw_mon_status(void) { return mon_done_f ? 2u | (mon_M + 2) << 16 : 0; }
int hw_mon_read(unsigned k, int64_t *i, int64_t *q)
{
	if (k >= 1024) return -1;
	*i = llround(mon_acc[k][0]);
	*q = llround(mon_acc[k][1]);
	return 0;
}
uint32_t hw_dcu1_status(void) { return 0x3; }
int hw_dcu1_built(void) { return 1; }
static unsigned sim_mon_sel;                 /* the CSR's record of the request, as on the SoC */
int hw_mon_sel(unsigned sel) { sim_mon_sel = sel & 1; return mon_sel_write(sim_mon_sel); }   /* delay.c, U107 P16 */
unsigned hw_mon_sel_get(void) { return sim_mon_sel; }
uint32_t hw_board_levels(void) { return 1u | 1u << 8 | 1u << 9; }      /* BUCK5_PG high; both inputs built */
int hw_imu_events(int n, uint32_t *count, uint64_t *stamp)
{
	*count = (uint32_t)(vt_us / 1000 * (n ? 1 : 2)) & 0xffff;               /* 2 kHz and 1 kHz data ready */
	*stamp = vt_us * 125;
	return 0;
}
void hw_pmcu_reset(int on)
{
	if (on && pm_mode != PM_RESET) {
		if (pm_waiting()) sim_resets_waiting++;     /* the option write pending: what the firmware must never do */
		refclk_stops();
		pm_nrst_low_us = vt_us;
		pm_mode = PM_RESET;
	} else if (!on && pm_mode == PM_RESET) {        /* released */
		sim_nrst_low_us = (uint32_t)(vt_us - pm_nrst_low_us);
		sim_nrst_pulses++;
		pm_release_us = vt_us;
		pmcu_boot();
	}
}
void hw_dcu1_tx(unsigned source, int idle) { (void)source; (void)idle; }

static uint8_t stage_buf[2 * 65536], pmcu_stage_buf[128 << 10];
uint8_t *hw_stage(void) { return stage_buf; }
uint32_t hw_stage_size(void) { return sizeof(stage_buf); }
uint8_t *hw_pmcu_stage(void) { return pmcu_stage_buf; }
uint32_t hw_pmcu_stage_size(void) { return sizeof(pmcu_stage_buf); }
void hw_reboot(void) { }
