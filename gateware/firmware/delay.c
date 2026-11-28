/* The MC100EP196B's delay word, through its TCA6416A (U107, 0x20 on the pMCU's I2C: docs/INTERFACES.md 2): the
 * hw_delay_* functions of hw.h.  The SoC (hw_soc.c) and the PC model (sim/hw_sim.c) supply only hw_i2c_write1 and
 * hw_i2c_read1, so the firmware and the model run this same code (gateware/README.md 8).
 *
 * The expander (TI TCA6416A data sheet SCPS194F, 8.6): an address, one command byte, then data.  Its registers are
 * pairs (0/1 the input ports, 2/3 the outputs, 6/7 the configuration, 0 = output); a second data byte goes to the
 * other register of the pair, and each byte acts at its own ACK (Figure 8-8).  At power-up the output registers hold
 * 0xFF and every port is an input; the board pulls every line low, so the chip comes up transparent at D = 0 (the
 * minimum delay).  Its ports: P00-P07 D0-D7, P10 D8, P11 D9, P12 LEN, P13 SETMIN, P14 SETMAX, P15 FTUNE (its 4.7 k is
 * DNP: kept 0), P16 MON_SEL (since 2026-11-27, the coordinator's item 4, M1: below), P17 spare (kept 0).
 *
 * MON_SEL, the monitor's RF switch: P16 drives the PE42540 U1402's V1 (its V2 is grounded; Table 5: V1 0 RF1, V1 1
 * RF2), RF1 being channel A's post-filter tap and RF2 channel B's (gen/sch_telem.py).  So 0 = P16 low = channel A,
 * 1 = P16 high = channel B, the same sense as the gateware's CSR (mon_ctl.sel, the correlator's control[20]).  R1413
 * (10 k to GND) holds V1 low, channel A, whenever P16 is an input: from power-up until the firmware first drives it.
 * U1402 runs on +3V3, U107's ports on +3V3_DLY, so P16 driving V1 never back-powers the switch, and MON_SEL is kept
 * independent of the delay word's enable:
 *   - mon_sel_write() writes the output register (0x03, bit 6) first, then makes P16 an output (0x07 bit 6 = 0), as
 *     for every other port (no port is ever driven with the power-up 1);
 *   - every write of 0x03 (port1()) carries the MON_SEL bit, so a delay set never moves it;
 *   - the delay word off (hw_delay_enable(0)) turns every port to an input except P16 once it is driven (port 1's
 *     configuration 0xBF), so MON_SEL keeps its channel while the delay chip is undriven; before that, 0xFF (all
 *     inputs, channel A by R1413);
 *   - an enable makes every port an output, P16 included, at the level the output register already holds.
 * The expander's own power-on reset (+3V3_DLY cycled) puts P16 back to an input, channel A; mon_sel_applied() reads
 * the pin back (CMD_MON_SEL reports it), and the next mon_sel_write() or enable drives it again.
 *
 * The rules:
 *   - the output registers are written before the configuration, so no port is ever driven with the power-up 0xFF;
 *   - off: the configuration 0xFF, every port an input, pulled low: the chip is not driven (the board's rule until
 *     the pMCU reports its PLL locked, since the chip's supply may come up after the FPGA);
 *   - LEN is high (the word held) except inside a set, and inside an enable until its last write.
 * A set, two transfers: 0x02 = D7..D0 while LEN still holds the old word, then (the pair) 0x03 = {LEN 0, SETMAX,
 * SETMIN, D9, D8}: LEN opens at the same ACK as D9 and D8 change, so the chip goes from the old word to the new one
 * in one step, never through a mixed word (writing 0x03 first, 511 -> 512 would pass 767 for 90 us); then 0x03 with
 * LEN 1: its rising edge latches the word with D settled for about 90 us (the chip asks for 200 ps).  About 0.7 ms a
 * set at libbase's 100 kHz.
 * An enable: the outputs (the word, LEN 0), then the configuration (every port an output), then LEN 1.  LEN stays low
 * while the ports turn to outputs (the level its pull-down already gave the chip), and rises only in a write of its
 * own: raised in the same byte as D8 and D9 are first driven, it would race them (the chip's setup time). */
#include "hw.h"

#define TCA_IN0 0x00
#define TCA_OUT0 0x02
#define TCA_OUT1 0x03
#define TCA_CFG0 0x06
#define P1_LEN    (1u << 2)
#define P1_SETMIN (1u << 3)
#define P1_SETMAX (1u << 4)
#define P1_MON_SEL (1u << 6)                 /* P16: the PE42540 U1402's V1, 0 channel A, 1 channel B */

static unsigned word = 512;                  /* the word the firmware holds (kept while the chip is off) */
static unsigned setmin_, setmax_;
static int enabled;
static unsigned mon_sel_;                    /* the channel asked for: 0 A, 1 B */
static int mon_driven;                       /* P16 is (to our knowledge) an output */

static int wr(unsigned cmd, const uint8_t *b, unsigned n)
{
	if (hw_i2c_write1(HW_DELAY_I2C_ADDR, cmd, b, n) == 0)
		return 0;
	return hw_i2c_write1(HW_DELAY_I2C_ADDR, cmd, b, n);      /* one retry: every write here is idempotent */
}

static uint8_t port1(int len)
{
	return (uint8_t)((word >> 8 & 3) | (len ? P1_LEN : 0) | (setmin_ ? P1_SETMIN : 0) | (setmax_ ? P1_SETMAX : 0) |
	                 (mon_sel_ ? P1_MON_SEL : 0));
}

/* the configuration with the delay word off: every port an input, but P16 while MON_SEL is driven */
static void undriven(void)
{
	uint8_t inputs[2] = {0xFF, (uint8_t)(mon_driven ? 0xFF & ~P1_MON_SEL : 0xFF)};
	wr(TCA_CFG0, inputs, 2);
}

void hw_delay_enable(int on)
{
	static const uint8_t outputs[2] = {0x00, 0x00};
	if (!on) {
		undriven();
		enabled = 0;
		return;
	}
	uint8_t out[2] = {(uint8_t)(word & 0xFF), port1(0)};
	uint8_t hold = port1(1);
	if (wr(TCA_OUT0, out, 2) || wr(TCA_CFG0, outputs, 2) || wr(TCA_OUT1, &hold, 1)) {
		undriven();                               /* the expander did not answer: leave the chip undriven */
		enabled = 0;
		return;
	}
	enabled = 1;
	mon_driven = 1;                               /* P16 is an output now too, at mon_sel_ */
}

int mon_sel_write(unsigned sel)
{
	mon_sel_ = sel & 1;
	uint8_t out = port1(enabled);                 /* LEN as it stands: high (held) while enabled; the delay's other
	                                                 bits as they are, so nothing but P16 moves */
	if (wr(TCA_OUT1, &out, 1))
		return -1;
	if (!mon_driven || !enabled) {                /* then P16 an output (enabled: it already is) */
		uint8_t cfg1 = enabled ? 0x00 : (uint8_t)(0xFF & ~P1_MON_SEL);
		if (wr(TCA_CFG0 + 1, &cfg1, 1))
			return -1;
		mon_driven = 1;
	}
	return 0;
}

unsigned mon_sel_value(void) { return mon_sel_; }

int mon_sel_applied(void)
{
	uint8_t in1;                                  /* the input port reads the pin, output or not */
	if (hw_i2c_read1(HW_DELAY_I2C_ADDR, TCA_IN0 + 1, &in1, 1))
		return -1;
	return (in1 & P1_MON_SEL) ? 1 : 0;
}

int hw_delay_enabled(void) { return enabled; }

int hw_delay_set(unsigned v, int setmin, int setmax)
{
	if (!enabled)
		return -1;
	word = v & 0x3FF;
	setmin_ = setmin & 1;
	setmax_ = setmax & 1;
	uint8_t open[2] = {(uint8_t)(word & 0xFF), port1(0)};    /* 0x02 (held: no effect yet), then 0x03, LEN low */
	uint8_t hold = port1(1);
	return wr(TCA_OUT0, open, 2) || wr(TCA_OUT1, &hold, 1) ? -1 : 0;
}

unsigned hw_delay_value(void) { return word; }

unsigned hw_delay_applied(void)
{
	uint8_t in[2];                                  /* the input ports read the pins, outputs or not */
	if (hw_i2c_read1(HW_DELAY_I2C_ADDR, TCA_IN0, in, 2))
		return HW_DELAY_UNREADABLE;
	return in[0] | (in[1] & 3u) << 8;
}

int hw_delay_busy(void) { return 0; }
