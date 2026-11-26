/* telemetry.h - ADC codes to volts, decibels and amps. */
#ifndef TELEMETRY_H
#define TELEMETRY_H
#include <stdint.h>
#include "config.h"
#include "heater.h"

/* the rails the pMCU's own ADC measures; each has a slot in the RAIL register block (regs.h) */
enum { RAIL_5V, RAIL_2V5_CML, RAIL_3V3, RAIL_N };

typedef struct {
    uint32_t vdda_mv;               /* from VREFINT and its factory calibration */
    uint32_t cc_mv[2];              /* MON_CC1, MON_CC2: the USB-C's CC lines (through 10 k), absolute */
    uint32_t rail_mv[RAIL_N];
    int16_t det_cdbm[2];
    uint32_t heat_ma[HEATER_N];
} telem_t;

/* cal: the 128-byte CAL block (regs.h layout) */
void telem_convert(const uint16_t codes[ADC_NCH], uint16_t vrefint_cal, const uint8_t *cal, telem_t *t);

#endif
