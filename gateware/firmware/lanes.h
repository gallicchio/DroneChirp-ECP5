/* The firmware's copy of each lane's source settings (the hardware's are write-only through hw.h). */
#ifndef LANES_H
#define LANES_H
#include <stdint.h>
struct lane_cfg { uint8_t source, prbs, txpol, rxpol; uint64_t fixed; };
extern struct lane_cfg lanecfg[2];
void lane_apply(int lane);
#endif
