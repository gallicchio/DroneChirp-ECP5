/* The eye scan (the coordinator's brief, 2026-11-25; DroneChirp-TXR gateware/sw/eye_search.py on the pod):
 *   1. RX_SEL low: each RX mux takes its flip-flop's 20 ohm output tap (loopback);
 *   1b. the burst is kept off the jacks: both channels on row A (10-350 MHz) and both attenuators at maximum
 *      (127, 31.75 dB) before anything transmits, the requested band and attenuation back after TX stops;
 *   2. each selected lane plays a PRBS (any pattern would do: the lag checker compares with what was sent); with
 *      enable_tx, TX_EN and the pMCU's output enable are both on for the scan and put back after;
 *   3. for each step of the delay word: set it, let the DCU's TX PLL and the CDR settle (`settle_us`, default
 *      2 ms: TN-02206 Table 8.3 gives loss of lock within 500 us; a lost lock is waited out, up to 50 ms), make both
 *      lag checkers search again, count for `dwell_us`;
 *   4. a step is clean on a lane when its checker locked and counted bits with no error; take the widest run of
 *      steps clean on every selected lane (both lanes share the one delay), and set its middle.
 * The lag moving by one bit between two clean windows is the flip-flop taking the next bit: the scan crossed a real
 * eye edge.  Sources, RX_SEL and TX_EN are restored afterwards. */
#include <string.h>
#include "eyescan.h"
#include "hw.h"
#include "pmcu.h"
#include "lanes.h"

static int wait_dcu(uint32_t timeout_us)
{
	uint32_t t0 = hw_us();
	while (hw_us() - t0 < timeout_us) {
		uint32_t s = hw_dcu_status();
		if (DCU_TX_READY(s) && !DCU_TX_LOL(s))
			return 0;
		hw_delay_us(200);
	}
	return -1;
}

int eyescan(const struct es_params *p, struct es_result *r)
{
	memset(r, 0, sizeof(*r));                        /* (r->found: bit 0 a window, bit 2 no band guard) */
	if (p->step == 0 || p->stop < p->start || p->stop > 1023 || !(p->lanes & 3))
		return ST_BAD_ARG;
	unsigned n = (p->stop - p->start) / p->step + 1;
	if (n > ES_MAX_STEPS)
		return ST_TOO_LONG;
	if (!hw_delay_enabled())                          /* the delay chip is held off: nothing to sweep */
		return ST_NOT_READY;
	uint32_t pod_ctl = hw_pod_control();
	unsigned orig_delay = hw_delay_value();
	uint32_t resets0 = hw_dcu_resets();
	struct hw_snapshot s;
	hw_snapshot(&s);
	/* Keep the burst off the jacks (the coordinator, 2026-11-25): both channels on row A (10-350 MHz) and both
	 * attenuators at their maximum for the scan, set BEFORE anything transmits, restored after it stops.  A scan
	 * that would turn TX on itself refuses to run if the pMCU does not answer. */
	uint16_t band0 = 0, atten_a = POD_ATTEN_MAX, atten_b = POD_ATTEN_MAX, drv;
	int guard = pod_read16(POD_BAND, &band0) == ST_OK && pod_read16(POD_ATTEN_A, &atten_a) == ST_OK &&
	            pod_read16(POD_ATTEN_B, &atten_b) == ST_OK &&
	            pod_write16(POD_ATTEN_A, POD_ATTEN_MAX) == ST_OK && pod_write16(POD_ATTEN_B, POD_ATTEN_MAX) == ST_OK &&
	            pod_band_value(0x0000, &drv) == ST_OK;
	if (!guard && p->enable_tx)
		return ST_I2C_NAK;
	r->found = guard ? 0 : 4;                         /* bit 2: band and attenuators NOT set (TX was the caller's) */
	/* loopback taps, PRBS on the selected lanes, and, if asked, both halves of the flip-flops' enable: TX_EN and the
	 * pMCU's CONTROL[0] (INTERFACES_POD.md 3.4: R-bar is TX_EN AND FF_EN; CONTROL resets with bit 0 clear) */
	uint16_t pmcu_ctl = 0;
	int pmcu_ok = p->enable_tx && pod_read16(POD_CONTROL, &pmcu_ctl) == ST_OK;
	if (pmcu_ok && !(pmcu_ctl & POD_CONTROL_OUTPUT_EN))
		pod_write16(POD_CONTROL, pmcu_ctl | POD_CONTROL_OUTPUT_EN);
	hw_pod_set(p->enable_tx ? 1 : (pod_ctl & 1), (pod_ctl >> 1) & 1, 0, (pod_ctl >> 3) & 1);
	unsigned prbs = p->prbs == 7 ? 1 : p->prbs == 15 ? 2 : 3;
	for (int ln = 0; ln < 2; ln++)
		if (p->lanes & (1u << ln))
			hw_lane_source(ln, 1, prbs, lanecfg[ln].txpol, lanecfg[ln].rxpol);
	for (unsigned i = 0; i < n; i++) {
		struct es_step *st = &r->steps[i];
		unsigned v = p->start + i * p->step;
		st->value = v;
		hw_delay_set(v, 0, 0);
		hw_delay_us(p->settle_us);
		if (wait_dcu(50000))
			continue;                                 /* TX PLL never re-locked: no data this step */
		for (int ln = 0; ln < 2; ln++)
			if (p->lanes & (1u << ln))
				hw_lag(ln, 1, 1);
		uint32_t t0 = hw_us();
		do {                                          /* the searches: ~100 us from lag 1, faster near the last */
			hw_snapshot(&s);
			int all = 1;
			for (int ln = 0; ln < 2; ln++)
				if ((p->lanes & (1u << ln)) && LAG_STATE(s.lane[ln].lag) != 2)
					all = 0;
			if (all)
				break;
			hw_delay_us(20);
		} while (hw_us() - t0 < 3000);
		for (int ln = 0; ln < 2; ln++)
			if (p->lanes & (1u << ln))
				hw_lag(ln, 0, 1);
		hw_trig_eyescan(1);                       /* TRIG OUT source 3: high for each step's count */
		hw_delay_us(p->dwell_us);
		hw_snapshot(&s);
		hw_trig_eyescan(0);
		for (int ln = 0; ln < 2; ln++) {
			uint32_t lag = s.lane[ln].lag;
			if (LAG_STATE(lag) == 2 && s.lane[ln].bits > 0)
				st->locked |= 1u << ln;
			if (LAG_INVERTED(lag))
				st->inverted |= 1u << ln;
		}
		st->err0 = (uint32_t)(s.lane[0].errors > 0xffffffffu ? 0xffffffffu : s.lane[0].errors);
		st->err1 = (uint32_t)(s.lane[1].errors > 0xffffffffu ? 0xffffffffu : s.lane[1].errors);
		st->lag0 = LAG_BITS(s.lane[0].lag);
		st->lag1 = LAG_BITS(s.lane[1].lag);
		st->bits = (uint32_t)(s.lane[p->lanes & 1 ? 0 : 1].bits > 0xffffffffu ? 0xffffffffu :
		                      s.lane[p->lanes & 1 ? 0 : 1].bits);
	}
	r->n = n;
	/* the widest run clean on every selected lane */
	unsigned best_len = 0, best_lo = 0, run = 0, lo = 0;
	for (unsigned i = 0; i < n; i++) {
		const struct es_step *st = &r->steps[i];
		int clean = 1;
		for (int ln = 0; ln < 2; ln++)
			if (p->lanes & (1u << ln))
				if (!(st->locked & (1u << ln)) || (ln ? st->err1 : st->err0))
					clean = 0;
		if (clean) {
			if (run == 0)
				lo = i;
			if (++run > best_len) {
				best_len = run;
				best_lo = lo;
			}
		} else
			run = 0;
	}
	if (best_len) {
		r->found |= 1;
		r->lo = r->steps[best_lo].value;
		r->hi = r->steps[best_lo + best_len - 1].value;
		r->best = (r->lo + r->hi) / 2;
	} else
		r->best = orig_delay;
	hw_delay_set(p->apply && r->found ? r->best : orig_delay, 0, 0);
	/* restore what the scan changed */
	for (int ln = 0; ln < 2; ln++)
		lane_apply(ln);
	hw_pod_set(pod_ctl & 1, (pod_ctl >> 1) & 1, (pod_ctl >> 2) & 1, (pod_ctl >> 3) & 1);
	if (pmcu_ok && !(pmcu_ctl & POD_CONTROL_OUTPUT_EN))
		pod_write16(POD_CONTROL, pmcu_ctl);
	if (guard) {                                      /* TX is off again: now the requested band and attenuation */
		pod_write16(POD_ATTEN_A, atten_a);
		pod_write16(POD_ATTEN_B, atten_b);
		pod_band_value(band0, &drv);
	}
	r->dcu_reinit = hw_dcu_resets() != resets0;
	return ST_OK;
}
