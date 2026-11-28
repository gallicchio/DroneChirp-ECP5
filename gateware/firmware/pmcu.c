#include "pmcu.h"
#include "config.h"
#include "hw.h"
#include "proto.h"

int pod_read(unsigned sub, uint8_t *buf, unsigned n)
{
	while (n) {
		unsigned k = n > POD_MAX_XFER ? POD_MAX_XFER : n;
		if (hw_i2c_read(cfg.pmcu_addr, sub, buf, k))
			return ST_I2C_NAK;
		sub += k; buf += k; n -= k;
	}
	return ST_OK;
}

int pod_write(unsigned sub, const uint8_t *buf, unsigned n)
{
	if (n == 0 || n > POD_MAX_XFER)                /* a multi-byte register is applied at the transaction's end */
		return ST_BAD_ARG;
	return hw_i2c_write(cfg.pmcu_addr, sub, buf, n) ? ST_I2C_NAK : ST_OK;
}

int pod_read16(unsigned off, uint16_t *v)
{
	uint8_t b[2];
	int st = pod_read(POD_BASE + off, b, 2);
	*v = b[0] | (b[1] << 8);
	return st;
}

int pod_write16(unsigned off, uint16_t v)
{
	uint8_t b[2] = {v & 0xff, v >> 8};
	return pod_write(POD_BASE + off, b, 2);
}

int pod_output_enable(int on)
{
	uint16_t c;
	int st = pod_read16(POD_CONTROL, &c);
	if (st)
		return st;
	c = on ? (c | POD_CONTROL_OUTPUT_EN) : (c & ~POD_CONTROL_OUTPUT_EN);
	return pod_write16(POD_CONTROL, c);
}

int pod_band(unsigned mask, unsigned code, uint16_t *band, uint16_t *driven)
{
	/* BAND [1:0] channel A's row, [3:2] channel B's (0-3 = rows A-D); the pMCU mutes, switches, waits 100 us and
	 * unmutes, normally within 1 ms (INTERFACES.md 3.1).  Wait for BAND_DRIVEN to show it, up to 50 ms. */
	uint16_t v;
	int st = pod_read16(POD_BAND, &v);
	if (st)
		return st;
	if (code > 3 || (mask & ~3u))
		return ST_BAD_ARG;
	for (int ch = 0; ch < 2; ch++)
		if (mask & (1u << ch))
			v = (v & ~(3u << (2 * ch))) | (code << (2 * ch));
	*band = v & 0x000F;
	return pod_band_value(v, driven);
}

int pod_band_value(uint16_t v, uint16_t *driven)
{
	int st;
	v &= 0x000F;
	if ((st = pod_write16(POD_BAND, v)))
		return st;
	uint32_t t0 = hw_us();
	do {
		if ((st = pod_read16(POD_BAND_DRIVEN, driven)))
			return st;
		if ((*driven & 0xF) == v)
			return ST_OK;
		hw_delay_us(500);
	} while (hw_us() - t0 < 50000);
	return ST_TIMEOUT;
}

int pod_pll_locked(void)
{
	uint16_t st;
	if (pod_read16(POD_STATUS, &st))
		return -1;
	return st & 1;
}

int delay_enable_checked(int how)
{
	/* 0 off; 1 on if the pMCU reports its PLL locked (the delay chip's supply and input are then up: the board's
	 * rule, docs/INTERFACES.md 1); 2 on regardless; 3 unchanged */
	if (how == 0) hw_delay_enable(0);
	else if (how == 2) hw_delay_enable(1);
	else if (how == 1) {
		if (pod_pll_locked() != 1)
			return ST_NOT_READY;
		hw_delay_enable(1);
	}
	return ST_OK;
}

/* the power block, once a second (an I2C read of 46 bytes: about 5 ms at 100 kHz, plus the pMCU's stretch) */
static struct pod_power power;
void pod_power_poll(void)
{
	static uint32_t t_last;
	uint32_t now = hw_us();
	if (power.valid && now - t_last < 1000000)
		return;
	t_last = now;
	uint16_t st;
	if (pod_read(POD_BASE + POD_POWER_BLOCK, power.raw, POD_POWER_BYTES) == ST_OK && pod_read16(POD_STATUS, &st) == ST_OK) {
		power.status = st;
		power.t_us = now;
		power.valid = 1;
	}
}
const struct pod_power *pod_power_cache(void) { return &power; }

/* PMCU_NRST (open drain): the pMCU restarts, and REFCLK and P2C_CLK stop for about 0.3 s after the release while
 * its PLL relocks (the firmware agent, 2026-11-25).  So: the delay chip undriven first (its expander's ports all
 * inputs, pulled low: the board's rule), the pulse, then wait (up to 5 s) for the pMCU to answer with its PLL locked,
 * and only then drive the delay chip again with the word it had (delay.c: outputs, configuration, LEN).  The DCU's own reset sequence (dcu_raw.py) re-acquires by itself when the refclk returns. */
int pod_reset(uint32_t *relock_ms)
{
	int was_on = hw_delay_enabled();
	unsigned word = hw_delay_value();
	hw_delay_enable(0);
	hw_pmcu_reset(1);
	hw_delay_us(1000);
	hw_pmcu_reset(0);
	uint32_t t0 = hw_us();
	int lk;
	hw_delay_us(100000);
	while ((lk = pod_pll_locked()) != 1 && hw_us() - t0 < 5000000)
		hw_delay_us(20000);
	*relock_ms = (hw_us() - t0) / 1000;
	if (lk != 1)
		return lk < 0 ? ST_I2C_NAK : ST_NOT_READY;
	if (was_on) {
		hw_delay_enable(1);
		hw_delay_set(word, 0, 0);
	}
	if (!cfg.alert_usb_limit)                         /* the pMCU came back with its default CONTROL */
		pod_alert_usb_limit(0);
	power.valid = 0;
	return ST_OK;
}

/* the alerts, at 10 Hz (pmcu.h) */
static struct pod_alert alert;
void pod_alert_poll(void)
{
	static uint32_t t_last;
	static int polled;
	uint32_t now = hw_us();
	if (polled && now - t_last < POD_ALERT_POLL_US)
		return;
	polled = 1;
	t_last = now;
	uint16_t st, latch;
	if (pod_read16(POD_STATUS, &st) != ST_OK || pod_read16(POD_ALERT_LATCH, &latch) != ST_OK) {
		alert.answered = 0;               /* the pMCU silent (in reset, or its bootloader): what it showed stands */
		return;
	}
	alert.answered = 1;
	alert.status = st;
	alert.latch = latch;
	alert.t_us = now;
	if (latch) {
		if (!alert.active)
			alert.count++;                /* an alert begins */
		alert.active = 1;
		alert.seen = 1;
		alert.bits |= latch;
		pod_write16(POD_ALERT_LATCH, latch);   /* write 1 to clear: what was read, nothing newer */
	} else
		alert.active = 0;
}
const struct pod_alert *pod_alert(void) { return &alert; }
uint32_t pod_alert_word(void)
{
	return (alert.active ? 0u : 1u << 1) | (alert.seen ? 1u << 2 : 0u) | (alert.answered ? 1u << 4 : 0u) |
	       (uint32_t)alert.count << 16;
}
void pod_alert_clear(void)
{
	alert.bits = 0;
	alert.seen = 0;
}

int pod_alert_usb_limit(int on)
{
	uint16_t c;
	int st = pod_read16(POD_CONTROL, &c);
	if (st)
		return st;
	c = on ? (c | POD_CONTROL_ALERT_USB) : (c & ~POD_CONTROL_ALERT_USB);
	return pod_write16(POD_CONTROL, c);
}
