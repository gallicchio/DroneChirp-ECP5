/* telemetry.c - conversions.  The ADC's reference is VREF+ = VDDA = +3V3 (INTERFACES 3.3), so a pin's voltage is
 * code x VDDA / full scale, and VDDA comes from the internal reference: VDDA = 3.0 V x VREFINT_CAL / VREFINT. */
#include "telemetry.h"
#include "regs.h"

static uint32_t pin_mv(uint16_t code, uint32_t vdda) { return (uint32_t)(((uint64_t)code * vdda + ADC_FULL_SCALE / 2) / ADC_FULL_SCALE); }

static int16_t cal16(const uint8_t *cal, unsigned off) { return (int16_t)(cal[off] | (cal[off + 1] << 8)); }

/* each group's current-sense channel: HEAT1-3_I on IN8-IN10, HEAT4_I on IN5 (PA5) */
static const uint8_t heat_ch[HEATER_N] = { ADC_HEAT1_I, ADC_HEAT2_I, ADC_HEAT3_I, ADC_HEAT4_I };

void telem_convert(const uint16_t c[ADC_NCH], uint16_t vrefint_cal, const uint8_t *cal, telem_t *t)
{
    uint32_t vref = c[ADC_VREFINT];
    /* VREFINT_CAL is a single 12-bit conversion; the scan is 16 x oversampled */
    t->vdda_mv = vref ? (uint32_t)(((uint64_t)ADC_VREFINT_CAL_MV * vrefint_cal * 16u + vref / 2) / vref) : 3300u;
    t->cc_mv[0] = pin_mv(c[ADC_CC1], t->vdda_mv);     /* the source's Rp across the 5.1 k Rd, in volts (not ratiometric) */
    t->cc_mv[1] = pin_mv(c[ADC_CC2], t->vdda_mv);
    t->rail_mv[RAIL_5V] = pin_mv(c[ADC_MON_5V], t->vdda_mv) * DIV_5V_DEN / DIV_5V_NUM;
    t->rail_mv[RAIL_2V5_CML] = pin_mv(c[ADC_MON_2V5_CML], t->vdda_mv) * DIV_RAIL_DEN / DIV_RAIL_NUM;
    t->rail_mv[RAIL_3V3] = t->vdda_mv;
    /* the ADL5904s' VRMS (through 1 k into PA2/PA3): P = V / slope + intercept, the level at the detector's input
     * (config.h: 36.5 mV/dB and -35.2 dBm by default, specified over -30 to +15 dBm, 0.19-1.83 V; CAL per board) */
    for (int ch = 0; ch < 2; ch++) {
        int32_t mv = (int32_t)pin_mv(c[ADC_DET_A + ch], t->vdda_mv);
        int32_t slope = (uint16_t)cal16(cal, CAL_DET_SLOPE(ch));
        int32_t icpt = cal16(cal, CAL_DET_INTERCEPT(ch));
        if (slope <= 0)
            slope = DET_SLOPE_UV_PER_DB;
        int32_t v = mv * 100000 / slope + icpt;        /* P = V / slope + intercept, in 0.01 dBm */
        t->det_cdbm[ch] = (int16_t)(v > 32767 ? 32767 : (v < -32768 ? -32768 : v));
    }
    for (int k = 0; k < HEATER_N; k++)
        t->heat_ma[k] = pin_mv(c[heat_ch[k]], t->vdda_mv) * 1000u / HEATER_SENSE_MOHM;
}
