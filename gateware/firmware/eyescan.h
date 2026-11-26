/* The eye scan: centre both lanes' GT data in the retiming flip-flops' eye with the MC100EP196B delay. */
#ifndef EYESCAN_H
#define EYESCAN_H
#include <stdint.h>
#include "proto.h"
#define ES_MAX_STEPS 80
struct es_params { uint16_t start, stop, step; uint8_t lanes, apply, prbs, enable_tx; uint32_t settle_us, dwell_us; };
struct es_result { uint16_t best, lo, hi, n; uint8_t found, dcu_reinit; struct es_step steps[ES_MAX_STEPS]; };
int eyescan(const struct es_params *p, struct es_result *r);
#endif
