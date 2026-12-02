#include <string.h>
#include "clocks.h"

/* CLK25's meter counts sys cycles (CLK25 x 5/2): its edges are sys cycles x 2/5 */
static uint64_t edges(const struct hw_clocks *c, int id, uint32_t count)
{
	uint64_t e = (uint64_t)count * c->c[id].scale;
	return id == CLK_CLK25 ? e * 2 / 5 : e;
}

uint32_t clocks_hz(const struct hw_clocks *c, int id, int pps)
{
	if (!c->c[id].built || (pps && !(c->pps_present & (1u << c->pps_sel))))
		return 0;
	return (uint32_t)edges(c, id, pps ? c->c[id].pps : c->c[id].gate);
}

static int32_t ppb_of(uint64_t counted, uint64_t nominal)
{
	if (!nominal)
		return 0;
	return (int32_t)((int64_t)((counted * 1000000000ull + nominal / 2) / nominal) - 1000000000ll);
}

int32_t clocks_ppb(const struct hw_clocks *c, int id)
{
	if (!c->c[id].built || !c->c[id].pps || !(c->pps_present & (1u << c->pps_sel)))
		return 0;
	if (id == CLK_CLK25)                          /* sys cycles against 62.5 MHz: no rounding of the 2/5 */
		return ppb_of(c->c[id].pps, (uint64_t)c->c[id].nominal_hz * 5 / 2);
	return ppb_of((uint64_t)c->c[id].pps * c->c[id].scale, c->c[id].nominal_hz);
}

/* REF_MON: its running count at each PPS edge; the difference over n seconds gives 100 / n ppb */
#define RING 17
static uint32_t ring_total[RING], ring_seq[RING];
static int ring_n, ring_head;
static uint32_t last_pps_seq = 0xffffffffu;

void clocks_poll(void)
{
	static uint32_t t_last;
	uint32_t now = hw_us();
	if (now - t_last < 100000)                    /* ten times a second is plenty */
		return;
	t_last = now;
	struct hw_clocks c;
	hw_clocks(&c);
	uint32_t s = (c.seq >> 8) & 0xff;
	if (s == last_pps_seq || !c.c[CLK_REF_MON].built || !c.c[CLK_REF_MON].present ||
	    !(c.pps_present & (1u << c.pps_sel)))
		return;
	if (ring_n && ((s - ring_seq[(ring_head + RING - 1) % RING]) & 0xff) != 1)
		ring_n = 0;                           /* a PPS was missed between polls: start the run again */
	last_pps_seq = s;
	ring_total[ring_head] = c.c[CLK_REF_MON].pps_total;
	ring_seq[ring_head] = s;
	ring_head = (ring_head + 1) % RING;
	if (ring_n < RING)
		ring_n++;
}

/* REF_MON's nominal rate: the drone's 125 MHz, or a lab reference's 10 MHz, whichever the count is nearer */
static uint64_t ref_mon_nominal(uint64_t per_s)
{
	return per_s > 67500000ull ? 125000000ull : 10000000ull;
}

int32_t clocks_ref_mon_ppb(uint32_t *window_s)
{
	*window_s = 0;
	if (ring_n < 2)
		return 0;
	int newest = (ring_head + RING - 1) % RING, oldest = (ring_head + RING - ring_n) % RING;
	uint32_t n = (uint32_t)ring_n - 1;
	uint32_t d = ring_total[newest] - ring_total[oldest];
	*window_s = n;
	return ppb_of(d, ref_mon_nominal(d / n) * n);
}

uint32_t clocks_present_word(const struct hw_clocks *c)
{
	uint32_t w = 0;
	for (int i = 0; i < CLK_N; i++)
		w |= (uint32_t)(c->c[i].present & 1) << i | (uint32_t)(c->c[i].built & 1) << (8 + i);
	return w | (c->pps_present & 3) << 16;
}

void clocks_rows(const struct hw_clocks *c, struct clock_row *rows)
{
	for (int i = 0; i < CLK_N; i++) {
		struct clock_row *r = &rows[i];
		memset(r, 0, sizeof(*r));
		r->built = c->c[i].built;
		r->present = c->c[i].present;
		r->scale = c->c[i].scale;
		r->nominal_hz = c->c[i].nominal_hz;
		r->gate = c->c[i].gate;
		r->pps = c->c[i].pps;
		r->pps_total = c->c[i].pps_total;
		r->hz = clocks_hz(c, i, 0);
		r->hz_pps = clocks_hz(c, i, 1);
		r->ppb_pps = clocks_ppb(c, i);
	}
}
