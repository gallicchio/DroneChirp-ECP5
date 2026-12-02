/* The pMCU's recovery through its ROM bootloader (recover.h; docs/RECOVERY.md).
 *
 * The protocol (ST AN4221 over I2C; the frames as stm32flash's I2C port sends them, which follows AN4221):
 *   - every frame is one I2C write (START, 0x51 W, bytes, STOP) or one read (START, 0x51 R, bytes, STOP);
 *   - a command is [cmd, cmd ^ 0xFF]; the answer is one byte read: ACK 0x79, NACK 0x1F, or for the no-stretch
 *     commands BUSY 0x76 while the work goes on, so the host reads it again until ACK or NACK;
 *   - an address is [a31..24, a23..16, a15..8, a7..0, XOR of the four], then an ACK;
 *   - Get: [N, version, N commands] in ONE read of N + 2 bytes, then an ACK; a read of the wrong length is followed
 *     by a resync (an invalid command, answered NACK) and the command again with the length the device gave;
 *   - Get ID: [1, PID high, PID low], then an ACK;
 *   - Read Memory: the address, then [n - 1, its complement], an ACK, and n bytes in one read;
 *   - Write Memory (0x31, or 0x32 no-stretch): the address, then [n - 1, n bytes, XOR of all of them], an ACK;
 *   - Erase (0x44, or 0x45 no-stretch), I2C: [count - 1 (2 bytes, MSB first), their XOR], an ACK, then the pages
 *     [2 bytes each, MSB first ..., XOR of them all], an ACK when they are erased ("for I2C send a checksum after the
 *     number of pages", stm32flash after AN4221).  [FF FF 00] would erase everything, the CAL page too: never sent;
 *   - Go: the address, an ACK, and the device jumps.
 * Frames of one command must follow within the bootloader's I2C time-out (AN2606 Table 243: 1 s for the G07x), or
 * it resets.
 *
 * The board (INTERFACES.md 3, 7, 8): in its ROM the pMCU leaves HEAT_ARM and WDT_EN to their pull-downs (every heater
 * off, the FPGA's watchdog off), PLL_CE to its pull-down (REFCLK and P2C_CLK stop), so the delay chip is taken off
 * first (pod_quiesce) and driven again only when the pMCU's PLL is locked again (pod_resume), as for a PMCU_NRST
 * pulse.  No reset, by any path, while BOOT_OPT says WAITING (pmcu.h). */
#include <string.h>
#include "recover.h"
#include "pmcu.h"
#include "config.h"
#include "hw.h"
#include "proto.h"
#include "safety.h"
#include "dc_crc32.h"

#define T_ACK_US      100000u          /* an ordinary answer */
#define T_PAGE_US     60000u           /* a page erase: 22 ms typical, 40 ms at most (DS12232); and margin */
#define T_WRITE_US    100000u          /* 32 double words at 85 us, and margin */

static int frame_w(const uint8_t *b, unsigned n) { return hw_i2c_raw_write(BL_I2C_ADDR, b, n) ? ST_I2C_NAK : ST_OK; }

static int ack_wait(uint32_t timeout_us)
{
	uint32_t t0 = hw_us();
	for (;;) {
		uint8_t b = 0;
		int got = hw_i2c_raw_read(BL_I2C_ADDR, &b, 1) == 0;
		if (got && b == BL_ACK)
			return ST_OK;
		if (got && b == BL_NACK)
			return ST_NACK;
		if (got && b != BL_BUSY)
			return ST_I2C_NAK;                    /* no sensible answer */
		if (hw_us() - t0 > timeout_us)
			return ST_TIMEOUT;
		wdt_service();
		hw_delay_us(got ? 1000 : 200);            /* BUSY: poll each millisecond; no answer: soon again */
	}
}

static int send_cmd(uint8_t cmd)
{
	uint8_t b[2] = {cmd, (uint8_t)(cmd ^ 0xFF)};
	int st = frame_w(b, 2);
	return st ? st : ack_wait(T_ACK_US);
}

static int send_addr(uint32_t a)
{
	uint8_t b[5] = {(uint8_t)(a >> 24), (uint8_t)(a >> 16), (uint8_t)(a >> 8), (uint8_t)a, 0};
	b[4] = b[0] ^ b[1] ^ b[2] ^ b[3];
	int st = frame_w(b, 5);
	return st ? st : ack_wait(T_ACK_US);
}

static void resync(void)                          /* an invalid command: the device answers NACK and starts over */
{
	uint8_t b[2] = {0xFF, 0x00};
	if (frame_w(b, 2) == ST_OK)
		ack_wait(T_ACK_US);
}

/* a command whose answer is [N, N + 1 bytes] then ACK, read in one frame of guess + 2 bytes (stm32flash's
 * stm32_guess_len_cmd for I2C) */
static int len_cmd(uint8_t cmd, uint8_t guess, uint8_t *buf, unsigned max)
{
	int st = send_cmd(cmd);
	if (st)
		return st;
	if (hw_i2c_raw_read(BL_I2C_ADDR, buf, guess + 2u))
		return ST_I2C_NAK;
	if (buf[0] != guess) {
		uint8_t n = buf[0];
		if (n + 2u > max)
			return ST_TOO_LONG;
		resync();
		if ((st = send_cmd(cmd)))
			return st;
		if (hw_i2c_raw_read(BL_I2C_ADDR, buf, n + 2u) || buf[0] != n)
			return ST_I2C_NAK;
	}
	return ack_wait(T_ACK_US);
}

int bl_probe(struct bl_info *i)
{
	uint8_t b[2 + 32 + 2];
	memset(i, 0, sizeof(*i));
	int st = len_cmd(0x00, BL_GET_GUESS, b, sizeof(b) - 2);
	if (st)
		return st;
	i->version = b[1];
	i->ncmds = b[0] < 32 ? b[0] : 32;
	memcpy(i->cmds, b + 2, i->ncmds);
	i->cmd_write = 0x31;
	i->cmd_erase = 0x44;
	for (unsigned k = 0; k < i->ncmds; k++) {
		if (i->cmds[k] == 0x32) i->cmd_write = 0x32;
		if (i->cmds[k] == 0x45) i->cmd_erase = 0x45;
	}
	if ((st = len_cmd(0x02, 1, b, sizeof(b) - 2)))
		return st;
	i->pid = (uint16_t)(b[1] << 8 | b[2]);
	return ST_OK;
}

int bl_read_mem(uint32_t addr, uint8_t *buf, unsigned n)
{
	if (n == 0 || n > 256)
		return ST_BAD_ARG;
	int st = send_cmd(0x11);
	if (!st) st = send_addr(addr);
	if (!st) st = send_cmd((uint8_t)(n - 1));
	if (!st && hw_i2c_raw_read(BL_I2C_ADDR, buf, n))
		st = ST_I2C_NAK;
	return st;
}

int bl_write_mem(const struct bl_info *i, uint32_t addr, const uint8_t *buf, unsigned n)
{
	static uint8_t f[1 + 256 + 1];
	if (n < 8 || n > 256 || n % 8 || addr % 8)        /* the G0 programs double words */
		return ST_BAD_ARG;
	int st = send_cmd(i->cmd_write);
	if (!st) st = send_addr(addr);
	if (st)
		return st;
	uint8_t cs = (uint8_t)(n - 1);
	f[0] = cs;
	for (unsigned k = 0; k < n; k++) {
		f[1 + k] = buf[k];
		cs ^= buf[k];
	}
	f[1 + n] = cs;
	st = frame_w(f, n + 2);
	return st ? st : ack_wait(T_WRITE_US);
}

int bl_erase_pages(const struct bl_info *i, unsigned first, unsigned count)
{
	static uint8_t f[2 * BL_PAGES + 1];
	if (count == 0 || first >= BL_CAL_PAGE || count > BL_CAL_PAGE - first)   /* never the CAL page (no wrap) */
		return ST_BAD_ARG;
	int st = send_cmd(i->cmd_erase);
	if (st)
		return st;
	uint8_t nb[3] = {(uint8_t)((count - 1) >> 8), (uint8_t)(count - 1), 0};
	nb[2] = nb[0] ^ nb[1];
	if ((st = frame_w(nb, 3)) || (st = ack_wait(T_ACK_US)))
		return st;
	uint8_t cs = 0;
	unsigned k = 0;
	for (unsigned p = first; p < first + count; p++) {
		f[k++] = (uint8_t)(p >> 8);
		f[k++] = (uint8_t)p;
		cs ^= (uint8_t)(p >> 8) ^ (uint8_t)p;
	}
	f[k++] = cs;
	st = frame_w(f, k);
	return st ? st : ack_wait(T_ACK_US + count * T_PAGE_US);
}

int bl_go(uint32_t addr)
{
	int st = send_cmd(0x21);
	return st ? st : send_addr(addr);
}

/* -- in and out ------------------------------------------------------------------------------------------------- */
static void fill_bl(struct recover_result *r, const struct bl_info *i)
{
	r->state |= RS_BL;
	r->bl_version = i->version;
	r->ncmds = i->ncmds;
	r->pid = i->pid;
}

static int app_answers(void)
{
	uint16_t lo, hi;
	return pod_read16(POD_ID, &lo) == ST_OK && pod_read16(POD_ID + 2, &hi) == ST_OK &&
	       ((uint32_t)hi << 16 | lo) == POD_ID_VALUE;
}

int recover_probe(struct recover_result *r)
{
	struct bl_info i;
	uint16_t v;
	memset(r, 0, sizeof(*r));
	if (bl_probe(&i) == ST_OK)
		fill_bl(r, &i);
	if (app_answers()) {
		r->state |= RS_APP;
		if (pod_read16(POD_VERSION, &v) == ST_OK)
			r->app_version = v;
	}
	if (pod_boot_opt(&r->boot_opt) == ST_OK)
		r->state |= RS_BOOTOPT;
	return ST_OK;
}

static int bl_wait(struct bl_info *i, uint32_t us)
{
	uint32_t t0 = hw_us();
	do {
		if (bl_probe(i) == ST_OK)
			return ST_OK;
		wdt_service();
		hw_delay_us(20000);
	} while (hw_us() - t0 < us);
	return ST_NOT_READY;
}

static int quiesced;
static void quiesce(void)
{
	if (quiesced)
		return;
	quiesced = 1;
	pod_quiesce();                                /* the delay chip undriven: its PLL is about to stop */
	uint32_t c = hw_pod_control();
	hw_pod_set(0, 0, (c >> 2) & 1, (c >> 3) & 1);  /* TX_EN low (the flip-flops are reset meanwhile anyway) */
}

int recover_enter(unsigned method, struct recover_result *r)
{
	struct bl_info i;
	memset(r, 0, sizeof(*r));
	if (method > 2)
		return ST_BAD_ARG;
	if (bl_probe(&i) == ST_OK) {                  /* there already (a blank pMCU starts there by itself) */
		fill_bl(r, &i);
		r->method = RM_ALREADY;
		return ST_OK;
	}
	int app = app_answers();
	if (app)
		r->state |= RS_APP;
	if (pod_boot_opt(&r->boot_opt) == ST_OK)
		r->state |= RS_BOOTOPT;
	if (method == 1 && !app)
		return ST_I2C_NAK;
	if (!pod_reset_allowed())                     /* the option write pending: no reset, by any path */
		return ST_BUSY;
	if (app && method != 2) {                     /* its firmware jumps to the ROM (the pMCU's app.c EV_BOOTLOADER) */
		quiesce();
		pod_write16(POD_BOOT_KEY, POD_BOOT_KEY_ROM);
		if (bl_wait(&i, 500000) == ST_OK) {
			fill_bl(r, &i);
			r->method = RM_KEY;
			return ST_OK;
		}
		if (method == 1)
			return ST_NOT_READY;
	}
	/* the pin (INTERFACES.md 7): BOOT0 high, PMCU_NRST low for 1 ms or more, released, BOOT0 high 10 ms more, let
	 * go.  It works once the pMCU's firmware has cleared nBOOT_SEL (BOOT_OPT [0] = 0); a blank pMCU needs none of it */
	quiesce();
	hw_pmcu_boot0(1);
	hw_delay_us(100);
	hw_pmcu_reset(1);
	hw_delay_us(2000);
	hw_pmcu_reset(0);
	hw_delay_us(10000);
	hw_pmcu_boot0(0);
	if (bl_wait(&i, 500000) == ST_OK) {
		fill_bl(r, &i);
		r->method = RM_PIN;
		return ST_OK;
	}
	return ST_NOT_READY;
}

int recover_exit(unsigned method, struct recover_result *r)
{
	struct bl_info i;
	memset(r, 0, sizeof(*r));
	if (method > 1)
		return ST_BAD_ARG;
	int in_bl = bl_probe(&i) == ST_OK;
	if (!in_bl && method == 1)
		return ST_NOT_READY;
	if (!in_bl && !pod_reset_allowed())           /* the firmware runs: this is an ordinary reset, same rule */
		return ST_BUSY;
	quiesce();
	uint32_t t0 = hw_us();
	int st;
	if (method == 0) {                            /* a clean start from the main flash: BOOT0 low */
		hw_pmcu_boot0(0);
		hw_pmcu_reset(1);
		hw_delay_us(1000);
		hw_pmcu_reset(0);
		t0 = hw_us();
		r->method = RM_RESET;
		int up = 0;
		while (!(up = app_answers()) && hw_us() - t0 < 1000000) {
			wdt_service();
			hw_delay_us(20000);
		}
		/* still in the ROM: a pMCU that was blank at power-up keeps its empty-check flag through a reset, so it
		 * starts its bootloader again (AN2606); Go starts the image without a reset */
		if (!up && bl_probe(&i) == ST_OK) {
			if ((st = bl_go(BL_FLASH_BASE)))
				return st;
			r->method = RM_RESET_GO;
		}
	} else {
		if ((st = bl_go(BL_FLASH_BASE)))
			return st;
		r->method = RM_GO;
	}
	while (!app_answers() && hw_us() - t0 < 3000000) {
		wdt_service();
		hw_delay_us(20000);
	}
	uint16_t v;
	if (!app_answers())
		return ST_NOT_READY;
	r->state |= RS_APP;
	if (pod_read16(POD_VERSION, &v) == ST_OK)
		r->app_version = v;
	uint32_t ms;
	quiesced = 0;
	return pod_resume(t0, &ms);                   /* the delay chip again once its PLL is locked */
}

/* -- images ------------------------------------------------------------------------------------------------------ */
static uint32_t stg_size, stg_crc;
static int stg_ok;

int pmcu_img_begin(uint32_t size)
{
	if (size < 8 || size > PMCU_IMG_MAX || size > hw_pmcu_stage_size())
		return size < 8 ? ST_BAD_ARG : ST_TOO_LONG;
	memset(hw_pmcu_stage(), 0xFF, size);
	stg_size = size;
	stg_ok = 0;
	return ST_OK;
}

int pmcu_img_data(uint32_t off, const uint8_t *d, uint32_t n)
{
	if (!stg_size || off > stg_size || n > stg_size - off)
		return ST_BAD_ARG;
	memcpy(hw_pmcu_stage() + off, d, n);
	stg_ok = 0;
	return ST_OK;
}

static int region_valid(uint32_t base, struct pmcu_img *out)
{
	struct pmcu_img_hdr h;
	uint8_t b[256];
	out->size = out->crc = 0;
	if (hw_flash_read(base, &h, sizeof(h)) || h.magic != PMCU_IMG_MAGIC || h.size < 8 || h.size > PMCU_IMG_MAX)
		return 0;
	uint32_t c = 0;
	for (uint32_t o = 0; o < h.size; o += sizeof(b)) {
		uint32_t k = h.size - o < sizeof(b) ? h.size - o : sizeof(b);
		hw_flash_read(base + PMCU_IMG_HDR + o, b, k);
		c = dc_crc32(c, b, k);
	}
	if (c != h.crc32)
		return 0;
	out->size = h.size;
	out->crc = c;
	return 1;
}

int pmcu_img_commit(uint32_t crc, int save)
{
	if (!stg_size)
		return ST_BAD_ARG;
	uint32_t c = dc_crc32(0, hw_pmcu_stage(), stg_size);
	if (c != crc)
		return ST_CRC_ERROR;
	stg_crc = c;
	stg_ok = 1;
	if (!save)
		return ST_OK;
	uint32_t base = hw_flash_offset("pmcu");
	struct pmcu_img_hdr h = {PMCU_IMG_MAGIC, stg_size, c, 0};
	struct pmcu_img back;
	if (hw_flash_erase(base, PMCU_IMG_HDR + PMCU_IMG_MAX) || hw_flash_write(base + PMCU_IMG_HDR, hw_pmcu_stage(), stg_size) ||
	    hw_flash_write(base, &h, sizeof(h)) || !region_valid(base, &back))
		return ST_FLASH_ERROR;
	return ST_OK;
}

void pmcu_img_info(struct pmcu_img *staged, struct pmcu_img *flash, struct pmcu_img *golden)
{
	staged->size = stg_ok ? stg_size : 0;
	staged->crc = stg_ok ? stg_crc : 0;
	region_valid(hw_flash_offset("pmcu"), flash);
	region_valid(hw_flash_offset("golden_pmcu"), golden);
}

/* bytes [off, off + n) of the image from its source */
static int img_read(unsigned source, uint32_t off, uint8_t *b, uint32_t n)
{
	if (source == 0) {
		memcpy(b, hw_pmcu_stage() + off, n);
		return 0;
	}
	return hw_flash_read(hw_flash_offset(source == 1 ? "pmcu" : "golden_pmcu") + PMCU_IMG_HDR + off, b, n);
}

/* an image that starts like a G071's: the stack pointer in its 36 kB of RAM, the reset vector a Thumb address in the
 * flash below the CAL page */
static int looks_like_g0(unsigned source)
{
	uint8_t v[8];
	img_read(source, 0, v, 8);
	uint32_t sp = v[0] | v[1] << 8 | v[2] << 16 | (uint32_t)v[3] << 24;
	uint32_t pc = v[4] | v[5] << 8 | v[6] << 16 | (uint32_t)v[7] << 24;
	return sp > 0x20000000u && sp <= 0x20009000u && (pc & 1) && pc >= BL_FLASH_BASE && pc < BL_FLASH_BASE + PMCU_IMG_MAX;
}

int recover_flash(unsigned source, unsigned flags, struct recover_result *r)
{
	static uint8_t want[256], got[256];
	struct pmcu_img im;
	struct bl_info i;
	uint32_t size;
	if (source == 0) {
		if (!stg_ok)
			return ST_NOT_READY;
		size = stg_size;
	} else if (source <= 2) {
		if (!region_valid(hw_flash_offset(source == 1 ? "pmcu" : "golden_pmcu"), &im))
			return ST_NOT_READY;
		size = im.size;
	} else
		return ST_BAD_ARG;
	if (!(flags & RF_FORCE) && !looks_like_g0(source))
		return ST_BAD_ARG;
	int st = recover_enter(0, r);
	if (st)
		return st;
	if ((st = bl_probe(&i)))
		return st;
	if (i.pid != BL_PID_G07X)                     /* not the chip the image is for: nothing written */
		return ST_BAD_ARG;
	unsigned pages = (size + BL_PAGE - 1) / BL_PAGE;
	for (unsigned p = 0; p < pages; p += 16) {
		unsigned k = pages - p < 16 ? pages - p : 16;
		if ((st = bl_erase_pages(&i, p, k)))
			return st;
		r->pages += k;
		wdt_service();
	}
	for (uint32_t o = 0; o < size; o += 256) {
		uint32_t n = size - o < 256 ? size - o : 256, n8 = (n + 7) & ~7u;
		memset(want, 0xFF, sizeof(want));
		img_read(source, o, want, n);
		int blank = 1;
		for (uint32_t k = 0; k < n8; k++)
			blank &= want[k] == 0xFF;
		if (!blank && (st = bl_write_mem(&i, BL_FLASH_BASE + o, want, n8)))
			return st;
		if (!blank)
			r->bytes += n8;
		wdt_service();
	}
	if (!(flags & RF_NO_VERIFY)) {
		for (uint32_t o = 0; o < size; o += 256) {
			uint32_t n = size - o < 256 ? size - o : 256;
			img_read(source, o, want, n);
			if ((st = bl_read_mem(BL_FLASH_BASE + o, got, n)))
				return st;
			for (uint32_t k = 0; k < n; k++)
				if (got[k] != want[k] && r->errors < 0xFFFF)
					r->errors++;
			wdt_service();
		}
		if (r->errors)                            /* stay in the ROM: heaters and watchdog off, try again */
			return ST_VERIFY_ERROR;
	}
	if (flags & RF_STAY)
		return ST_OK;
	struct recover_result x;
	st = recover_exit(0, &x);
	r->state |= x.state;
	r->app_version = x.app_version;
	r->method |= (uint8_t)(x.method << 4);        /* [3:0] the way in, [7:4] the way out */
	return st;
}
