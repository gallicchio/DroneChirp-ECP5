/* heater.h - the four heater loops: PI with clamping anti-windup, a rate limit, per-group and total power limits.
 * Loop k regulates TMP117 k (U505-U508 at 0x48-0x4B; their places: sim/THERMAL_LAYOUT.md, four groups).  Gains:
 * src/gen/heater_params.h (tools/heater_design.py derives them from sim/thermal_layout.py's model of the layout). */
#ifndef HEATER_H
#define HEATER_H
#include <stdint.h>

#define HEATER_N 4

typedef struct {
    int16_t t_c100[HEATER_N];       /* the loops' sensors */
    uint8_t run[HEATER_N];          /* 0: this loop is off (sensor failed, heater fault, heaters disabled, over-temp) */
    int16_t setpoint_c100;
    uint16_t total_max_mw;          /* the cap in effect: min(HEATER_MAX_MW, what the power source allows) */
    uint16_t group_max_mw[HEATER_N];/* what each group can make: full-scale current x the 5 V rail */
    uint16_t gain_pct;              /* HEATER_GAIN_PCT */
    float dt_s;
} heater_in_t;

void heater_init(void);
void heater_step(const heater_in_t *in);
float heater_mw(int k);             /* the applied (limited) command */
float heater_total_mw(void);        /* the four applied commands' sum */
float heater_demand_mw(void);       /* what the loops asked for at the last step, each within its group's limit, before
                                     * the total cap: more than the cap means the cap is what limits them */
int heater_limit(float total_max_mw);   /* scale the applied commands down now if their sum exceeds the cap (a power
                                         * source that can give less, at once); 1 if it did */
float heater_integral(int k);
void heater_reset(int k);           /* command and integrator to zero */

/* F1301's input-current cap (config.h "F1301"): the drone current allowed, mA, FUSE_IN_PCT % of the fuse's continuous
 * rating re-rated at t_c100 (U1413); t_ok 0: unreadable, the FUSE_IN_FALLBACK_C point */
uint16_t heater_fuse_in_limit_ma(int16_t t_c100, int t_ok);
/* the heaters' total that puts the drone current at the middle of the band below i_lim_ma: heat_mw (now) + (i_lim_ma -
 * FUSE_IN_HYST_MA / 2 - i_in_ma) x v_in_mv x FUSE_IN_EFF_PCT %, within 0 .. HEATER_MAX_MW_LIMIT */
float heater_fuse_in_target_mw(float heat_mw, uint32_t i_lim_ma, int32_t i_in_ma, uint32_t v_in_mv);
/* the same without U1302: FUSE_IN_EFF_PCT % x FUSE_IN_FALLBACK_VIN_MV x i_lim_ma less the board's own 5 V power */
float heater_fuse_in_fallback_mw(uint32_t i_lim_ma, int32_t p_board_mw);
/* on the drone with USB attached: (USB_I_LIMIT_MA - +5V's current) x USB_ATTACHED_V_MV, within 0 .. HEATER_MAX_MW_LIMIT;
 * i5_ok 0: not measured, USB_ATTACHED_I5V_FALLBACK_MA */
uint16_t heater_usb_attached_cap_mw(int32_t i5_ma, int i5_ok);

#endif
