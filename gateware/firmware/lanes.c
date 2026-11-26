#include "lanes.h"
#include "hw.h"
struct lane_cfg lanecfg[2] = {{3, 3, 0, 0, 0}, {3, 3, 0, 0, 0}};   /* power-up: zeros (TX_EN stays low: INTERFACES.md 6) */
void lane_apply(int lane)
{
	struct lane_cfg *c = &lanecfg[lane];
	hw_lane_fixed(lane, c->fixed);
	hw_lane_source(lane, c->source, c->prbs, c->txpol, c->rxpol);
}
