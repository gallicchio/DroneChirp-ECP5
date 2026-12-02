/* The STM32G071's ROM bootloader on I2C, as a model for the firmware's recover.c (stm32_bl.h).
 *
 * It keeps what the host relies on, and is strict where the real one may be lenient:
 *   - frames: [cmd, ~cmd] then an ACK (0x79) or NACK (0x1F) read as one byte; addresses with their XOR; Get as [N,
 *     version, N commands] in one read, then an ACK; Get ID [1, 0x04, 0x60]; Read Memory [n - 1, ~] then n bytes;
 *     Write Memory [n - 1, data, XOR]; Erase [count - 1 (2 bytes), XOR], ACK, [pages (2 bytes each), XOR] (I2C);
 *     Go [address, XOR];
 *   - the no-stretch commands (0x32, 0x45) answer BUSY (0x76) while the work lasts (85 us a double word, 22 ms a
 *     page); the others hold the clock instead (virtual time moves on; a hold over 35 ms is counted, since the
 *     FPGA's master gives up waiting for SCL then);
 *   - writes must be 8-byte aligned, a multiple of 8 bytes, at most 256, onto erased flash (the G0 programs double
 *     words); reads and writes inside the 128 kB flash only; Go only to 0x08000000;
 *   - a frame more than 1 s after the previous one of the same command is the bootloader's I2C time-out (AN2606 Table
 *     243): a system reset (hw_sim.c decides where the chip goes);
 *   - a read with nothing to send is not acknowledged, and every departure from the protocol is counted
 *     (blm.proto_errors, blm.overreads), as is any erase of page 63, the pMCU's CAL page (blm.cal_touched). */
#include <string.h>
#include "stm32_bl.h"

uint8_t blm_flash[BLM_FLASH_SIZE];
int blm_version = 0x12;
struct blm_stats blm;

enum { S_CMD, S_ADDR, S_RM_N, S_WM_DATA, S_ER_N, S_ER_PAGES };
static int st;
static uint8_t cur;                  /* the command in progress */
static uint32_t addr;
static unsigned er_n;
static uint8_t q[300];               /* the data the device will send */
static unsigned qn;
static int ack_pending, data_pending, then_data, ack_after_data, go_pending;
static uint8_t ack_val;
static uint64_t busy_until, last_frame;

static const uint8_t cmds12[] = {0x00, 0x01, 0x02, 0x11, 0x21, 0x31, 0x32, 0x44, 0x45, 0x63, 0x64, 0x73, 0x74, 0x82,
                                 0x83, 0x92, 0x93, 0xA1};

void blm_enter(void)
{
	st = S_CMD;
	ack_pending = data_pending = then_data = ack_after_data = go_pending = 0;
	busy_until = 0;
	last_frame = vt_us;
}

int blm_flash_valid(void)
{
	return !(blm_flash[0] == 0xFF && blm_flash[1] == 0xFF && blm_flash[2] == 0xFF && blm_flash[3] == 0xFF);
}

static void reply(uint8_t v) { ack_pending = 1; ack_val = v; }
static void nack(void) { reply(0x1F); st = S_CMD; then_data = 0; blm.nacks++; }
static uint8_t xorsum(const uint8_t *b, unsigned n) { uint8_t x = 0; while (n--) x ^= *b++; return x; }
static int implemented(uint8_t c) { return c == 0x00 || c == 0x02 || c == 0x11 || c == 0x21 || c == 0x31 || c == 0x32 ||
                                           c == 0x44 || c == 0x45; }
static int pending(void) { return st != S_CMD || ack_pending || data_pending; }

static int timed_out(void)
{
	if (pending() && vt_us - last_frame > 1000000) {
		blm.timeouts++;
		blm_enter();
		sim_blm_timeout();
		return 1;
	}
	return 0;
}

int blm_write(const uint8_t *b, unsigned n)
{
	if (timed_out())
		return -1;
	last_frame = vt_us;
	blm.frames++;
	if (ack_pending || data_pending)          /* the host wrote while the device had something to send */
		blm.proto_errors++;
	ack_pending = data_pending = then_data = ack_after_data = 0;
	switch (st) {
	case S_CMD:
		if (n != 2 || (b[0] ^ b[1]) != 0xFF || !implemented(b[0])) {
			if (n != 2)
				blm.proto_errors++;
			nack();                           /* (0xFF 0x00 is the host's resync: NACK is the answer it wants) */
			return 0;
		}
		cur = b[0];
		reply(0x79);
		if (cur == 0x00) {
			unsigned k = sizeof(cmds12) - (blm_version == 0x11 ? 1 : 0);
			q[0] = (uint8_t)k;
			q[1] = (uint8_t)blm_version;
			memcpy(q + 2, cmds12, k);
			qn = k + 2;
			then_data = ack_after_data = 1;
		} else if (cur == 0x02) {
			q[0] = 1; q[1] = 0x04; q[2] = 0x60;
			qn = 3;
			then_data = ack_after_data = 1;
		} else if (cur == 0x44 || cur == 0x45)
			st = S_ER_N;
		else
			st = S_ADDR;
		return 0;
	case S_ADDR:
		if (n != 5 || xorsum(b, 5)) { nack(); return 0; }
		addr = (uint32_t)b[0] << 24 | (uint32_t)b[1] << 16 | (uint32_t)b[2] << 8 | b[3];
		if (cur == 0x21) {
			if (addr != BLM_FLASH_BASE) { nack(); return 0; }
			reply(0x79);
			go_pending = 1;
			st = S_CMD;
			return 0;
		}
		if (addr < BLM_FLASH_BASE || addr >= BLM_FLASH_BASE + BLM_FLASH_SIZE) { nack(); return 0; }
		reply(0x79);
		st = cur == 0x11 ? S_RM_N : S_WM_DATA;
		return 0;
	case S_RM_N: {
		unsigned len = b[0] + 1u;
		if (n != 2 || (b[0] ^ b[1]) != 0xFF || addr - BLM_FLASH_BASE + len > BLM_FLASH_SIZE) { nack(); return 0; }
		memcpy(q, blm_flash + (addr - BLM_FLASH_BASE), len);
		qn = len;
		reply(0x79);
		then_data = 1;
		st = S_CMD;
		return 0;
	}
	case S_WM_DATA: {
		unsigned len = b[0] + 1u, off = addr - BLM_FLASH_BASE;
		if (n != len + 2 || xorsum(b, n) || len % 8 || addr % 8 || off + len > BLM_FLASH_SIZE) { nack(); return 0; }
		for (unsigned k = 0; k < len; k++)
			if (blm_flash[off + k] != 0xFF) { nack(); return 0; }    /* programming onto unerased flash */
		if (off + len > 63 * BLM_PAGE)
			blm.cal_touched++;
		memcpy(blm_flash + off, b + 1, len);
		blm.written += len;
		busy_until = vt_us + len / 8 * 85;
		reply(0x79);
		st = S_CMD;
		return 0;
	}
	case S_ER_N: {
		if (n != 3 || (b[0] ^ b[1]) != b[2]) { nack(); return 0; }
		unsigned v = (unsigned)b[0] << 8 | b[1];
		if (v == 0xFFFF) {                    /* mass erase: everything, the CAL page too */
			memset(blm_flash, 0xFF, sizeof(blm_flash));
			blm.mass_erases++;
			blm.cal_touched++;
			busy_until = vt_us + 25000;
			reply(0x79);
			st = S_CMD;
			return 0;
		}
		if (v >= 64) { nack(); return 0; }
		er_n = v + 1;
		reply(0x79);
		st = S_ER_PAGES;
		return 0;
	}
	case S_ER_PAGES:
		if (n != 2 * er_n + 1 || xorsum(b, n)) { nack(); return 0; }
		for (unsigned k = 0; k < er_n; k++)
			if (((unsigned)b[2 * k] << 8 | b[2 * k + 1]) >= 64) { nack(); return 0; }
		for (unsigned k = 0; k < er_n; k++) {
			unsigned p = (unsigned)b[2 * k] << 8 | b[2 * k + 1];
			memset(blm_flash + p * BLM_PAGE, 0xFF, BLM_PAGE);
			blm.erased_pages++;
			if (p == 63)
				blm.cal_touched++;
		}
		busy_until = vt_us + er_n * 22000;
		reply(0x79);
		st = S_CMD;
		return 0;
	}
	return -1;
}

int blm_read(uint8_t *b, unsigned n)
{
	if (timed_out())
		return -1;
	last_frame = vt_us;
	blm.frames++;
	if (ack_pending) {
		if (n != 1)
			blm.proto_errors++;
		memset(b, 0xFF, n);
		if (vt_us < busy_until) {
			if (cur == 0x32 || cur == 0x45) {   /* no-stretch: BUSY, ask again */
				b[0] = 0x76;
				blm.busy++;
				return 0;
			}
			if (busy_until - vt_us > 35000)
				blm.long_stretch++;
			vt_us = busy_until;                 /* the clock held low until the work is done */
		}
		b[0] = ack_val;
		ack_pending = 0;
		if (then_data && ack_val == 0x79)
			data_pending = 1;
		then_data = 0;
		if (go_pending && ack_val == 0x79) {
			go_pending = 0;
			blm.gos++;
			sim_blm_go();
		}
		return 0;
	}
	if (data_pending) {
		for (unsigned k = 0; k < n; k++)
			b[k] = k < qn ? q[k] : 0xFF;
		if (n > qn)
			blm.overreads++;
		data_pending = 0;
		if (ack_after_data && n == qn)
			reply(0x79);                         /* Get, Get ID: an ACK after the data (a read of the wrong length
			                                        ends the command: the host resyncs) */
		ack_after_data = 0;
		return 0;
	}
	blm.proto_errors++;                          /* nothing to send */
	return -1;
}
