/* app.h - the board's supervisor: power-up order, the power source and the heaters' cap, PLL, attenuators, heaters,
 * telemetry, the alert latch (ALERT_N's place since 2026-11-27), LEDs. */
#ifndef APP_H
#define APP_H
#include <stdint.h>
#include "telemetry.h"

void app_init(void);
void app_poll(void);                /* the main loop's body: never blocks for more than the PLL's ~1 ms SPI burst
                                     * (a band change adds BAND_EDGE_GAP_US + BAND_SETTLE_US, 140 us at most) */

/* for the tests */
typedef struct {
    uint8_t i2c_addr;               /* the I2C1 slave's address: HOST_I2C_ADDR from app_init() */
    uint8_t refclk_on, outputs_on, ff_en;
    uint8_t overtemp, warmup, zone_ok, rail_bad, therm;
    uint8_t band;                   /* BAND_DRIVEN: the 2-bit rows V1/V2 now select, A in [1:0], B in [3:2] */
    uint8_t gnss_bad;               /* +2V8_GNSS out of range with the LNAs drawing current (STATUS[15]) */
    uint8_t pll_rail_ok, rf_rail_ok;/* +3V3_PLL, +3V3_RF up: the gates for PLL_CE and the attenuators' SPI */
    uint8_t source;                 /* SRC_*: the power source (POWER_SOURCE) */
    uint8_t cc_class, cc_on_cc2;    /* the USB-C source's advertisement (CC_*), and on which line */
    uint8_t cc_valid;               /* U1204 gave the last CC reading (0: it failed, or the chip is missing or failed) */
    uint32_t cc_mv[2];              /* that reading: MON_CC1, MON_CC2 (0 when not valid) */
    uint8_t usb_limit;              /* STATUS[13]: the heaters limited by the USB-C source */
    uint8_t mon_rail_bad, adc_rail_bad;   /* the telemetry chips' rail check (any RAIL_BAD bit); the ADC's */
    uint16_t rail_bad_bits;         /* RAIL_BAD without the ADC's bit */
    uint16_t status, alert_latch, faults, faults2;
    telem_t tm;
} app_view_t;
const app_view_t *app_view(void);

#endif
