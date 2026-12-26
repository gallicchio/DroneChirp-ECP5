/* The UDP command server (tools/proto.py is the protocol; tools/dctx_ecp5.py the host).  Portable: it runs on the
 * SoC (main.c) and on a PC (sim/sim_device.c) on the same hw.h. */
#include <string.h>
#include <stddef.h>
#include "cmd.h"
#include "proto.h"
#include "hw.h"
#include "config.h"
#include "memcheck.h"
#include "patterns.h"
#include "pmcu.h"
#include "eyescan.h"
#include "lanes.h"
#include "dc_crc32.h"
#include "clocks.h"
#include "safety.h"
#include "recover.h"

#define FW_VERSION 0x0100            /* 1.0 */
#define IDENT_ID   0x45354344u       /* "DC5E" */

static uint8_t rbuf[sizeof(struct proto_rhdr) + PROTO_MAX_PAYLOAD + 64];
static uint32_t last_seq = 0xffffffffu;
static uint8_t last_cmd;
static uint32_t last_len;
static uint8_t cache[sizeof(rbuf)];
static struct es_result es;
static uint32_t cap_words, cap_decim;

static uint8_t *payload(void) { return rbuf + sizeof(struct proto_rhdr); }

static uint32_t finish(const struct proto_hdr *h, int status, uint32_t n)
{
	struct proto_rhdr *r = (struct proto_rhdr *)rbuf;
	r->magic = PROTO_MAGIC;
	r->version = PROTO_VERSION;
	r->cmd = h->cmd | 0x80;
	r->flags = 0;
	r->seq = h->seq;
	r->status = status;
	r->pad[0] = r->pad[1] = r->pad[2] = 0;
	return sizeof(*r) + (status ? 0 : n);
}

static void fill_status(struct rep_status *o)
{
	struct hw_snapshot s;
	hw_snapshot(&s);
	memset(o, 0, sizeof(*o));
	o->dcu_status = hw_dcu_status();
	o->dcu_resets = hw_dcu_resets();
	o->pod_status = hw_pod_status() | pod_alert_word();   /* ALERT_N's bits from the poll of ALERT_LATCH (pmcu.c) */
	o->pod_control = hw_pod_control();
	o->delay_value = hw_delay_value();
	o->delay_applied = hw_delay_applied();
	o->delay_busy = hw_delay_busy();
	struct hw_clocks c;
	hw_clocks(&c);
	o->freq_dp = c.c[CLK_DP].gate;
	o->freq_refclk = c.c[CLK_P2C].gate;
	o->freq_eth_rx = c.c[CLK_ETH_RX].gate;
	o->count = s.count;
	o->start_state = s.start_state;
	o->start_count = s.start_count;
	o->n_starts = s.n_starts;
	o->lane0_pos = s.lane[0].pos; o->lane0_lag = s.lane[0].lag; o->lane0_bits = s.lane[0].bits;
	o->lane0_errors = s.lane[0].errors; o->lane0_errwords = s.lane[0].errwords; o->lane0_events = s.lane[0].events;
	o->lane1_pos = s.lane[1].pos; o->lane1_lag = s.lane[1].lag; o->lane1_bits = s.lane[1].bits;
	o->lane1_errors = s.lane[1].errors; o->lane1_errwords = s.lane[1].errwords; o->lane1_events = s.lane[1].events;
	o->lane0_k = pat[0].k; o->lane0_r = pat[0].r; o->lane0_p0 = pat[0].p0; o->lane0_source = lanecfg[0].source;
	o->lane1_k = pat[1].k; o->lane1_r = pat[1].r; o->lane1_p0 = pat[1].p0; o->lane1_source = lanecfg[1].source;
	o->cap_status = hw_capture_status();
	o->cap_start_count = hw_capture_start_count();
	o->cap_dma0 = hw_capture_dma(0);
	o->cap_dma1 = hw_capture_dma(1);
	o->clk_present = clocks_present_word(&c);
	uint32_t win;
	o->ref_mon_ppb = clocks_ref_mon_ppb(&win);
	if (!win)
		o->ref_mon_ppb = clocks_ppb(&c, CLK_REF_MON);
	o->clk25_ppb = clocks_ppb(&c, CLK_CLK25);
	uint32_t hz[2 * CLK_N];                       /* the 16 Hz fields, in CLOCK_NAMES order, two a clock */
	for (int i = 0; i < CLK_N; i++) {
		hz[2 * i] = clocks_hz(&c, i, 0);
		hz[2 * i + 1] = clocks_hz(&c, i, 1);
	}
	memcpy((uint8_t *)o + offsetof(struct rep_status, clk25_hz), hz, sizeof(hz));
	o->mon_status = hw_mon_status();
	o->dcu1_status = hw_dcu1_status();
	o->board_levels = hw_board_levels();
	uint32_t cnt;
	uint64_t stamp;
	hw_imu_events(0, &cnt, &stamp); o->imu0_count = cnt; o->imu0_stamp = stamp;
	hw_imu_events(1, &cnt, &stamp); o->imu1_count = cnt; o->imu1_stamp = stamp;
	const struct pod_power *pw = pod_power_cache();
	o->power_age_ms = pw->valid ? (hw_us() - pw->t_us) / 1000 : 0xffffffffu;
	const struct pod_alert *al = pod_alert();
	o->pmcu_status = al->answered ? al->status : pw->status;   /* the 10 Hz poll's, the fresher */
	/* the block's 8 words, then RAILX_MV[7] (block +0x10) and RAILX_MA[7] (+0x20): the reply's own order */
	uint8_t *dst = (uint8_t *)o + offsetof(struct rep_status, power_source);
	memcpy(dst, pw->raw, 16);
	memcpy(dst + 16, pw->raw + 0x10, 14);
	memcpy(dst + 30, pw->raw + 0x20, 14);
}

/* the monitor: the window ROMs from the 160 coefficients (80 I, 80 Q), as tools/monlib.py rom_entries */
static uint32_t mon_period, mon_periods, mon_dtheta;
static int mon_start(const struct req_mon_start *a, uint32_t ql, struct rep_mon_start *o)
{
	if (!hw_mon_built())
		return ST_NOT_READY;
	if (ql < sizeof(*a) + 160 || a->period_words == 0 || a->period_words % 10 || a->period_words > 10240 ||
	    a->periods == 0 || a->periods > 65535 || a->source > 4)
		return ST_BAD_ARG;
	const int8_t *c = (const int8_t *)a->coeffs;
	hw_mon_stop();
	int sum[2] = {0, 0};
	for (int k = 0; k < 2; k++)
		for (int g = 0; g < 20; g++)
			for (int e = 0; e < 16; e++) {
				int v = 0;
				for (int b = 0; b < 4; b++)
					if (e >> b & 1)
						v += c[80 * k + 4 * g + b];
				hw_mon_rom(20 * k + g, e, v);
				if (e == 15)
					sum[k] += v;
			}
	hw_mon_config(a->source, a->invert, a->lane, a->shift, a->mon_sel, a->period_words, a->periods, a->dtheta,
	              sum[0], sum[1]);
	mon_period = a->period_words; mon_periods = a->periods; mon_dtheta = a->dtheta;
	hw_mon_start();
	o->samples = a->period_words / 10;
	return ST_OK;
}

static int do_txen(const struct req_txen *q, struct rep_txen *o)
{
	uint32_t c = hw_pod_control();
	int st = ST_OK;
	if (q->pod)                                   /* the pMCU's half of the flip-flops' enable (CONTROL[0]) */
		st = pod_output_enable(q->on);
	hw_pod_set(q->on ? 1 : 0, q->force ? 1 : 0, (c >> 2) & 1, (c >> 3) & 1);
	o->pod_status = hw_pod_status() | pod_alert_word();
	return st;
}

uint32_t cmd_handle(const uint8_t *req, uint32_t len, cmd_send_fn send)
{
	const struct proto_hdr *h = (const struct proto_hdr *)req;
	if (len < sizeof(*h) || h->magic != PROTO_MAGIC || h->version != PROTO_VERSION)
		return 0;                                 /* not ours: no answer */
	if (h->seq == last_seq && h->cmd == last_cmd && h->cmd != CMD_CAP_READ) {
		memcpy(rbuf, cache, last_len);            /* a repeat: the reply again, no second action */
		return last_len;
	}
	const uint8_t *q = req + sizeof(*h);
	uint32_t ql = len - sizeof(*h);
	uint8_t *p = payload();
	int st = ST_OK;
	uint32_t n = 0;
#define NEED(t) do { if (ql < sizeof(struct t)) { st = ST_BAD_ARG; goto done; } } while (0)
	switch (h->cmd) {
	case CMD_INFO: {
		struct rep_info *o = (struct rep_info *)p;
		o->id = IDENT_ID; o->fw_version = FW_VERSION; o->proto_version = PROTO_VERSION;
		o->linerate_mbps = hw_linerate_mbps(); o->refclk_khz = hw_refclk_khz();
		o->pattern_depth = hw_pattern_depth(); o->capture_fifo = hw_capture_fifo();
		o->sys_clk_hz = hw_sys_clk_hz(); o->uptime_s = hw_uptime_s();
		o->ip = net_ip ? net_ip : cfg.ip; o->eb_ip = cfg.eb_ip; o->net_dhcp = net_dhcp;
		memcpy(o->mac, cfg.mac, 6); memcpy(o->eb_mac, cfg.eb_mac, 6);
		o->udp_port = cfg.udp_port; o->pmcu_addr = cfg.pmcu_addr; o->device_25f = hw_is_25f();
		const char *id = hw_ident();
		uint32_t l = strlen(id);
		memcpy(o->ident, id, l);
		n = sizeof(*o) + l;
		break;
	}
	case CMD_STATUS:
		fill_status((struct rep_status *)p);
		n = sizeof(struct rep_status);
		break;
	case CMD_REG_READ: {
		NEED(req_reg_read);
		const struct req_reg_read *a = (const void *)q;
		if (a->n == 0 || a->n > PROTO_MAX_PAYLOAD / 4) { st = ST_BAD_ARG; break; }
		for (uint32_t i = 0; i < a->n; i++) {
			uint32_t v = hw_bus_read(a->addr + 4 * i);
			memcpy(p + 4 * i, &v, 4);
		}
		n = 4 * a->n;
		break;
	}
	case CMD_REG_WRITE: {
		NEED(req_reg_write);
		const struct req_reg_write *a = (const void *)q;
		hw_bus_write(a->addr, a->value);
		break;
	}
	case CMD_PAT_BEGIN: {
		NEED(req_pat_begin);
		const struct req_pat_begin *a = (const void *)q;
		st = pat_begin(a->lane, a->nbits, a->p0);
		if (!st) {
			pat[a->lane].crc32 = 0;
			/* remember whether to save at commit: kept in the high bit of the slot */
			pat_save_slot[a->lane] = a->save ? a->slot : NO_SLOT;
		}
		break;
	}
	case CMD_PAT_DATA: {
		NEED(req_pat_data);
		const struct req_pat_data *a = (const void *)q;
		st = pat_data(a->lane, a->offset, a->data, ql - sizeof(*a));
		break;
	}
	case CMD_PAT_COMMIT: {
		NEED(req_pat_commit);
		const struct req_pat_commit *a = (const void *)q;
		struct pat_result r;
		st = pat_commit(a->lane, a->crc32, &r);
		if (!st && pat_save_slot[a->lane] != NO_SLOT)
			st = pat_save(a->lane, pat_save_slot[a->lane]);
		if (!st) {
			lanecfg[a->lane].source = 0;      /* play the pattern from now on */
			lane_apply(a->lane);
		}
		struct rep_pat_commit *o = (void *)p;
		o->k = r.k; o->r = r.r; o->words = r.words; o->verify_errors = r.verify_errors; o->nbits = r.nbits;
		n = sizeof(*o);
		break;
	}
	case CMD_PAT_FLASH: {
		NEED(req_pat_flash);
		const struct req_pat_flash *a = (const void *)q;
		struct pat_result r;
		memset(&r, 0, sizeof(r));
		st = pat_from_flash(a->lane, a->slot, a->p0, &r);
		if (!st) { lanecfg[a->lane].source = 0; lane_apply(a->lane); }
		struct rep_pat_flash *o = (void *)p;
		o->k = r.k; o->r = r.r; o->words = r.words; o->verify_errors = r.verify_errors; o->nbits = r.nbits;
		n = sizeof(*o);
		break;
	}
	case CMD_PAT_SLOTS: {
		for (unsigned s = 0; s < pat_slots() && n + 12 <= PROTO_MAX_PAYLOAD; s++) {
			uint32_t nb, crc;
			if (pat_slot_info(s, &nb, &crc) == ST_OK) {
				uint16_t ss = s, z = 0;
				memcpy(p + n, &ss, 2); memcpy(p + n + 2, &z, 2); memcpy(p + n + 4, &nb, 4); memcpy(p + n + 8, &crc, 4);
				n += 12;
			}
		}
		break;
	}
	case CMD_LANE: {
		NEED(req_lane);
		const struct req_lane *a = (const void *)q;
		if (a->lane > 1 || a->source > 3 || a->prbs > 3) { st = ST_BAD_ARG; break; }
		lanecfg[a->lane] = (struct lane_cfg){a->source, a->prbs ? a->prbs : 3, a->txpol & 1, a->rxpol & 1,
		                                     a->fixed & 0xFFFFFFFFFFull};
		lane_apply(a->lane);
		break;
	}
	case CMD_PHASE: {
		NEED(req_phase);
		const struct req_phase *a = (const void *)q;
		st = pat_set_phase(a->lane, a->p0);
		break;
	}
	case CMD_START: {
		NEED(req_start);
		const struct req_start *a = (const void *)q;
		if (a->mode > 3) { st = ST_BAD_ARG; break; }
		if (!DCU_TX_READY(hw_dcu_status())) { st = ST_NOT_READY; break; }
		hw_start(a->mode, a->target);
		struct hw_snapshot s;
		hw_snapshot(&s);
		((struct rep_start *)p)->count = s.count;
		n = sizeof(struct rep_start);
		break;
	}
	case CMD_STOP:
		hw_stop();
		break;
	case CMD_TXEN:
		NEED(req_txen);
		st = do_txen((const void *)q, (struct rep_txen *)p);
		n = sizeof(struct rep_txen);
		break;
	case CMD_POD_READ: {
		NEED(req_pod_read);
		const struct req_pod_read *a = (const void *)q;
		if (a->n == 0 || a->n > 128) { st = ST_BAD_ARG; break; }
		st = pod_read(a->sub, p, a->n);
		n = a->n;
		break;
	}
	case CMD_POD_WRITE: {
		NEED(req_pod_write);
		const struct req_pod_write *a = (const void *)q;
		if (a->n != ql - sizeof(*a)) { st = ST_BAD_ARG; break; }
		st = pod_write(a->sub, a->data, a->n);
		break;
	}
	case CMD_BAND: {
		NEED(req_band);
		const struct req_band *a = (const void *)q;
		struct rep_band *o = (void *)p;
		uint16_t band = 0, driven = 0;            /* locals: o's fields are packed (unaligned) */
		st = pod_band(a->mask, a->code, &band, &driven);
		o->band = band;
		o->driven = driven;
		n = sizeof(*o);
		break;
	}
	case CMD_DELAY: {
		NEED(req_delay);
		const struct req_delay *a = (const void *)q;
		if (a->value > 1023 || a->enable > 3) { st = ST_BAD_ARG; break; }
		st = delay_enable_checked(a->enable);
		if (!st && hw_delay_enabled())
			st = hw_delay_set(a->value, a->setmin, a->setmax) ? ST_TIMEOUT : ST_OK;
		struct rep_delay *o = (void *)p;
		o->applied = hw_delay_applied();
		o->enabled = hw_delay_enabled();
		n = sizeof(*o);
		break;
	}
	case CMD_EYESCAN: {
		NEED(req_eyescan);
		const struct req_eyescan *a = (const void *)q;
		struct es_params ep = {a->start, a->stop, a->step, a->lanes, a->apply & 1, a->prbs ? a->prbs : 31,
		                       (a->apply >> 1) & 1, a->settle_us, a->dwell_us};
		st = eyescan(&ep, &es);
		struct rep_eyescan *o = (void *)p;
		o->best = es.best; o->lo = es.lo; o->hi = es.hi; o->n = es.n; o->found = (es.found & 5) | (es.dcu_reinit << 1);
		uint32_t m = es.n * sizeof(struct es_step);
		if (sizeof(*o) + m > PROTO_MAX_PAYLOAD) { st = ST_TOO_LONG; break; }
		memcpy(o->steps, es.steps, m);
		n = sizeof(*o) + m;
		break;
	}
	case CMD_LOOPBACK: {
		NEED(req_loopback);
		const struct req_loopback *a = (const void *)q;
		for (int ln = 0; ln < 2; ln++)
			if (a->lanes & (1u << ln)) {
				if (a->action == 1) hw_lag(ln, 0, 1);
				if (a->action == 2) hw_lag(ln, 1, 1);
			}
		struct hw_snapshot s;
		hw_snapshot(&s);
		struct rep_loopback *o = (void *)p;
		o->lane0_lag = s.lane[0].lag; o->lane0_bits = s.lane[0].bits; o->lane0_errors = s.lane[0].errors;
		o->lane0_events = s.lane[0].events;
		o->lane1_lag = s.lane[1].lag; o->lane1_bits = s.lane[1].bits; o->lane1_errors = s.lane[1].errors;
		o->lane1_events = s.lane[1].events;
		n = sizeof(*o);
		break;
	}
	case CMD_PPS: {
		NEED(req_pps);
		const struct req_pps *a = (const void *)q;
		hw_pps_control(a->clear, a->falling);
		struct hw_snapshot s;
		hw_snapshot(&s);
		struct rep_pps *o = (void *)p;
		o->count = s.count;
		o->g_edge = s.pps[0].edge; o->g_interval = s.pps[0].interval; o->g_n = s.pps[0].n;
		o->g_level = s.pps[0].level; o->g_det = s.pps[0].det; o->g_pos0 = s.pps[0].pos0; o->g_pos1 = s.pps[0].pos1;
		o->f_edge = s.pps[1].edge; o->f_interval = s.pps[1].interval; o->f_n = s.pps[1].n;
		o->f_level = s.pps[1].level; o->f_det = s.pps[1].det; o->f_pos0 = s.pps[1].pos0; o->f_pos1 = s.pps[1].pos1;
		n = sizeof(*o);
		break;
	}
	case CMD_RXSEL: {
		NEED(req_rxsel);
		const struct req_rxsel *a = (const void *)q;
		uint32_t c = hw_pod_control();
		/* GNSS_EN first and a moment for the LNAs, then the mux (DroneChirp-TXR GATEWARE.md 1.1); then the
		 * receivers see a new source: make them re-acquire */
		hw_pod_set(c & 1, (c >> 1) & 1, (c >> 2) & 1, a->gnss_en & 1);
		hw_delay_us(10);
		hw_pod_set(c & 1, (c >> 1) & 1, a->rx_sel & 1, a->gnss_en & 1);
		if (((c >> 2) & 1) != (a->rx_sel & 1))
			hw_dcu_rx_restart(3);
		break;
	}
	case CMD_CAP_START: {
		NEED(req_cap_start);
		const struct req_cap_start *a = (const void *)q;
		static const uint8_t d[8] = {1, 2, 4, 5, 8, 10, 20, 40};
		uint32_t words = (a->words + 1) & ~1u;          /* even: the 40 -> 80-bit converter needs pairs */
		uint32_t bytes = words * 5;
		if (!(a->lanes & 3) || a->decim > 7 || a->trigger > 3 || !words || bytes > hw_sdram_capture_bytes()) {
			st = ST_BAD_ARG;
			break;
		}
		cap_words = words; cap_decim = d[a->decim];
		uint32_t b0 = hw_sdram_capture_offset(), b1 = b0 + hw_sdram_capture_bytes();
		hw_capture_arm(a->lanes, a->decim, a->trigger, a->source & 3, words, a->target, b0, b1);   /* [1]: monitor */
		((struct rep_cap_start *)p)->bytes_per_lane = bytes;
		n = sizeof(struct rep_cap_start);
		break;
	}
	case CMD_CAP_STATUS: {
		struct rep_cap_status *o = (void *)p;
		o->state = hw_capture_status(); o->start_count = hw_capture_start_count();
		o->dma0 = hw_capture_dma(0); o->dma1 = hw_capture_dma(1); o->words = cap_words; o->decim = cap_decim;
		n = sizeof(*o);
		break;
	}
	case CMD_CAP_READ: {
		/* stream the range back, 1024 bytes a packet; the host asks again for anything lost */
		NEED(req_cap_read);
		const struct req_cap_read *a = (const void *)q;
		uint32_t total = hw_sdram_capture_bytes();
		if (a->lane > 1 || a->offset > total || a->length > total - a->offset) { st = ST_BAD_ARG; break; }
		const uint8_t *src = hw_sdram(hw_sdram_capture_offset() + a->lane * total);
		uint32_t off = a->offset, end = a->offset + a->length;
		do {
			uint32_t k = end - off > 1024 ? 1024 : end - off;
			struct rep_cap_read *o = (void *)p;
			o->lane = a->lane; o->last = off + k >= end; o->pad[0] = o->pad[1] = 0; o->offset = off;
			memcpy(o->data, src + off, k);
			uint32_t l = finish(h, ST_OK, sizeof(*o) + k);
			if (!o->last)
				send(rbuf, l);
			else {
				n = sizeof(*o) + k;
				break;
			}
			off += k;
		} while (1);
		break;
	}
	case CMD_DDC: {
		NEED(req_ddc);
		const struct req_ddc *a = (const void *)q;
		int r = hw_ddc(a->enable, a->shift, a->dtheta0, a->dtheta1);
		((struct rep_ddc *)p)->present = r == 0;
		n = sizeof(struct rep_ddc);
		break;
	}
	case CMD_PMCU_RESET: {
		uint32_t ms = 0;
		st = pod_reset(&ms);
		((struct rep_pmcu_reset *)p)->relock_ms = ms;
		n = sizeof(struct rep_pmcu_reset);
		break;
	}
	case CMD_ALERT_USB: {
		NEED(req_alert_usb);
		const struct req_alert_usb *a = (const void *)q;
		st = pod_alert_usb_limit(a->on);
		uint16_t c = 0;
		if (st == ST_OK)
			st = pod_read16(POD_CONTROL, &c);
		if (st == ST_OK && a->save) {
			cfg.alert_usb_limit = a->on ? 1 : 0;
			st = config_save() ? ST_FLASH_ERROR : ST_OK;
		}
		struct rep_alert_usb *o = (void *)p;
		o->control = c; o->pad[0] = o->pad[1] = 0;
		n = sizeof(*o);
		break;
	}
	case CMD_ALERT: {
		NEED(req_alert);
		const struct req_alert *a = (const void *)q;
		const struct pod_alert *al = pod_alert();
		struct rep_alert *o = (void *)p;
		memset(o, 0, sizeof(*o));
		o->pmcu_status = al->status; o->latch = al->latch; o->bits = al->bits; o->count = al->count;
		o->flags = (al->active ? 1 : 0) | (al->seen ? 2 : 0) | (al->answered ? 4 : 0);
		o->age_ms = al->t_us ? (hw_us() - al->t_us) / 1000 : 0xffffffffu;
		if (a->clear)
			pod_alert_clear();
		n = sizeof(*o);
		break;
	}
	case CMD_RECOVER: {
		NEED(req_recover);
		const struct req_recover *a = (const void *)q;
		struct rep_recover *o = (void *)p;
		struct recover_result r;
		uint32_t dn = ql - sizeof(*a), m = 0;
		memset(&r, 0, sizeof(r));
		switch (a->action) {
		case 0: st = recover_probe(&r); break;
		case 1: st = recover_enter(a->method, &r); break;
		case 2: st = recover_exit(a->method, &r); break;
		case 3:
			if (a->n == 0 || a->n > 256) { st = ST_BAD_ARG; break; }
			st = bl_read_mem(a->addr, o->data, a->n);
			m = st ? 0 : a->n;
			break;
		case 4: {
			struct bl_info bi;
			st = bl_probe(&bi);
			if (!st) st = bl_write_mem(&bi, a->addr, a->data, dn);
			break;
		}
		case 5: {
			struct bl_info bi;
			st = bl_probe(&bi);
			if (!st) st = bl_erase_pages(&bi, a->addr, a->n);
			break;
		}
		case 6: st = recover_flash(a->source, a->flags, &r); break;
		default: st = ST_BAD_ARG;
		}
		o->state = r.state; o->method = r.method; o->bl_version = r.bl_version; o->ncmds = r.ncmds;
		o->pid = r.pid; o->boot_opt = r.boot_opt; o->bytes = r.bytes; o->pages = r.pages; o->errors = r.errors;
		o->app_version = r.app_version; o->pad[0] = o->pad[1] = 0;
		n = sizeof(*o) + m;
		break;
	}
	case CMD_PMCU_IMAGE: {
		NEED(req_pmcu_image);
		const struct req_pmcu_image *a = (const void *)q;
		switch (a->action) {
		case 0: break;
		case 1: st = pmcu_img_begin(a->size); break;
		case 2: st = pmcu_img_data(a->offset, a->data, ql - sizeof(*a)); break;
		case 3: st = pmcu_img_commit(a->crc32, a->save); break;
		default: st = ST_BAD_ARG;
		}
		struct pmcu_img si, fi, gi;
		pmcu_img_info(&si, &fi, &gi);
		struct rep_pmcu_image *o = (void *)p;
		o->staged_size = si.size; o->staged_crc = si.crc; o->flash_size = fi.size; o->flash_crc = fi.crc;
		o->golden_size = gi.size; o->golden_crc = gi.crc;
		n = sizeof(*o);
		break;
	}
	case CMD_WDT: {
		NEED(req_wdt);
		const struct req_wdt *a = (const void *)q;
		if (a->action > 3 || (a->save && (a->action == 0 || a->action == 3))) { st = ST_BAD_ARG; break; }
		if (a->action == 1 || a->action == 2)
			st = pod_wdt_arm(a->action == 1, a->save);
		else if (a->action == 3)
			hw_wdt_stop();
		struct rep_wdt *o = (void *)p;
		uint16_t c = 0, bo = 0, ca = 0;
		memset(o, 0, sizeof(*o));
		o->answered = pod_wdt_read(&c, &bo, &ca) == ST_OK;
		o->kicker = hw_wdt_status(); o->pmcu_control = c; o->boot_opt = bo; o->cal_wdt_arm = ca;
		n = sizeof(*o);
		break;
	}
	case CMD_FLASH: {
		NEED(req_flash);
		const struct req_flash *a = (const void *)q;
		if (a->action > 1) { st = ST_BAD_ARG; break; }
		struct flash_prot fp;
		flash_protect(a->action == 1, &fp);
		struct rep_flash *o = (void *)p;
		memset(o, 0, sizeof(*o));
		o->bitstream = hw_flash_offset("bitstream"); o->firmware = hw_flash_offset("firmware");
		o->pmcu = hw_flash_offset("pmcu"); o->config = hw_flash_offset("config");
		o->patterns = hw_flash_offset("patterns"); o->golden = hw_flash_offset("golden");
		o->golden_firmware = hw_flash_offset("golden_firmware"); o->golden_pmcu = hw_flash_offset("golden_pmcu");
		o->jump = hw_flash_offset("jump"); o->slots = pat_slots();
		o->sr1 = fp.sr1; o->sr2 = fp.sr2; o->sr3 = fp.sr3; o->prot_state = fp.state; o->problems = fp.problems;
		o->boot_state = flash_prot_boot()->state; o->sr_writes = fp.writes;
		n = sizeof(*o);
		break;
	}
	case CMD_CLOCKS: {
		NEED(req_clocks);
		const struct req_clocks *a = (const void *)q;
		if (a->action == 1)
			hw_clocks_pps_select(a->pps_sel);
		struct hw_clocks c;
		hw_clocks(&c);
		struct rep_clocks *o = (void *)p;
		o->pps_present = c.pps_present; o->pps_sys0 = c.pps_sys[0]; o->pps_sys1 = c.pps_sys[1];
		o->seq = c.seq; o->pps_sel = c.pps_sel;
		struct clock_row rows[CLK_N];
		clocks_rows(&c, rows);
		memcpy(o->rows, rows, sizeof(rows));
		n = sizeof(*o) + sizeof(rows);
		break;
	}
	case CMD_TRIG: {
		NEED(req_trig);
		const struct req_trig *a = (const void *)q;
		if (a->source > 7) { st = ST_BAD_ARG; break; }
		struct rep_trig *o = (void *)p;
		o->built = hw_trig(a->source, a->invert, a->level, a->width ? a->width : 125) == 0;
		o->control = hw_trig_control();
		o->pad[0] = o->pad[1] = o->pad[2] = 0;
		n = sizeof(*o);
		break;
	}
	case CMD_MON_START:
		NEED(req_mon_start);
		st = mon_start((const void *)q, ql, (void *)p);
		n = sizeof(struct rep_mon_start);
		break;
	case CMD_MON_STATUS: {
		struct rep_mon_status *o = (void *)p;
		memset(o, 0, sizeof(*o));
		o->state = hw_mon_status(); o->dcu1_status = hw_dcu1_status(); o->built = hw_mon_built();
		o->period_words = mon_period; o->periods = mon_periods; o->dtheta = mon_dtheta;
		n = sizeof(*o);
		break;
	}
	case CMD_MON_READ: {
		NEED(req_mon_read);
		const struct req_mon_read *a = (const void *)q;
		if (!hw_mon_built()) { st = ST_NOT_READY; break; }
		if (hw_mon_status() & 1) { st = ST_BUSY; break; }
		if (a->count > 80 || (uint32_t)a->offset + a->count > mon_period / 10) { st = ST_BAD_ARG; break; }
		struct rep_mon_read *o = (void *)p;
		o->offset = a->offset; o->count = a->count;
		for (unsigned k = 0; k < a->count && st == ST_OK; k++) {
			int64_t vi, vq;
			if (hw_mon_read(a->offset + k, &vi, &vq))
				st = ST_TIMEOUT;
			memcpy(o->data + sizeof(struct mon_sample) * k, &vi, 8);
			memcpy(o->data + sizeof(struct mon_sample) * k + 8, &vq, 8);
		}
		n = sizeof(*o) + a->count * sizeof(struct mon_sample);
		break;
	}
	case CMD_MON_SEL: {
		NEED(req_mon_sel);
		const struct req_mon_sel *a = (const void *)q;
		if (a->sel > 1) { st = ST_BAD_ARG; break; }
		if (hw_mon_sel(a->sel))                   /* U107's P16 (delay.c) did not acknowledge */
			st = ST_I2C_NAK;
		struct rep_mon_sel *o = (void *)p;
		int ap = mon_sel_applied();
		o->sel = hw_mon_sel_get(); o->dcu1 = hw_dcu1_built(); o->applied = ap < 0 ? 0xFF : (uint8_t)ap; o->pad[0] = 0;
		n = sizeof(*o);
		break;
	}
	case CMD_DCU1_TX: {
		NEED(req_dcu1_tx);
		const struct req_dcu1_tx *a = (const void *)q;
		if (a->source > 2) { st = ST_BAD_ARG; break; }
		if (!hw_dcu1_built()) { st = ST_NOT_READY; break; }
		hw_dcu1_tx(a->source, a->idle);
		((struct rep_dcu1_tx *)p)->dcu1_status = hw_dcu1_status();
		n = sizeof(struct rep_dcu1_tx);
		break;
	}
	case CMD_CFG_GET:
		memcpy(p, &cfg, sizeof(cfg));
		n = sizeof(cfg);
		break;
	case CMD_CFG_SET: {
		struct dc_config c;
		if (ql != sizeof(c)) { st = ST_BAD_ARG; break; }
		memcpy(&c, q, sizeof(c));
		config_seal(&c);
		if (c.magic != CONFIG_MAGIC) { st = ST_BAD_ARG; break; }
		if (c.boot_eyescan || c.boot_txen || c.boot_start_mode != 0xFF) { st = ST_BAD_ARG; break; }  /* P23 */
		cfg = c;
		break;
	}
	case CMD_CFG_SAVE:
		st = config_save() ? ST_FLASH_ERROR : ST_OK;
		break;
	case CMD_DCU: {
		NEED(req_dcu);
		const struct req_dcu *a = (const void *)q;
		uint8_t v = 0;
		switch (a->action) {
		case 0: hw_dcu_restart(); break;
		case 1: hw_dcu_rx_restart(a->sel & 3); break;
		case 2: st = hw_dcu_sci(0, a->sel, a->adr, 0, &v) ? ST_TIMEOUT : ST_OK; break;
		case 3: st = hw_dcu_sci(1, a->sel, a->adr, a->data, &v) ? ST_TIMEOUT : ST_OK; break;
		default: st = ST_BAD_ARG;
		}
		((struct rep_dcu *)p)->value = v;
		n = sizeof(struct rep_dcu);
		break;
	}
	case CMD_MEMCHECK: {
		NEED(req_memcheck);
		const struct req_memcheck *a = (const void *)q;
		struct rep_memcheck *o = (void *)p;
		uint32_t s = hw_dcu_status();
		struct memcheck r;
		memcheck(a->repair, &r);
		o->flags = r.has_table | r.has_pat[0] << 1 | r.has_pat[1] << 2 | DCU_MEM_OPEN(s) << 3 | DCU_MEM_SUSPECT(s) << 4;
		o->pad[0] = 0;
		o->table_bad = r.table_bad; o->first = r.table_first; o->left = r.left;
		o->pat0_bad = r.pat_bad[0]; o->pat1_bad = r.pat_bad[1];
		n = sizeof(*o);
		break;
	}
	case CMD_REBOOT:
		cmd_reboot_pending = 1;
		break;
	default:
		st = ST_BAD_CMD;
	}
done:;
	uint32_t l = finish(h, st, n);
	last_seq = h->seq;
	last_cmd = h->cmd;
	last_len = l;
	memcpy(cache, rbuf, l);
	return l;
}

const uint8_t *cmd_reply(void) { return rbuf; }
uint16_t pat_save_slot[2] = {NO_SLOT, NO_SLOT};
int cmd_reboot_pending;
uint32_t net_ip;
int net_dhcp;
