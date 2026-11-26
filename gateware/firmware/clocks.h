/* The clock meters' figures: Hz against CLK25 and against PPS, ppb, and REF_MON's ppb over up to 16 PPS
 * intervals (the running count at each PPS edge, sampled by clocks_poll from the main loop). */
#ifndef CLOCKS_H
#define CLOCKS_H
#include <stdint.h>
#include "hw.h"
#include "proto.h"

void clocks_poll(void);
uint32_t clocks_hz(const struct hw_clocks *c, int id, int pps);        /* edges a second; 0 if absent */
int32_t clocks_ppb(const struct hw_clocks *c, int id);                  /* the PPS count against nominal */
int32_t clocks_ref_mon_ppb(uint32_t *window_s);                         /* over the longest run polled */
void clocks_rows(const struct hw_clocks *c, struct clock_row *rows);
uint32_t clocks_present_word(const struct hw_clocks *c);
#endif
