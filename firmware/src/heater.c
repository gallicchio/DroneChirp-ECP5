/* heater.c - four PI loops (HEATER_N).
 *
 * Each step (every TMP117 cycle, 250 ms):
 *   e = setpoint - T                                   (C)
 *   u = Kp e + I                                       (mW)
 *   limited: 0 <= u <= the group's maximum; then all of them scaled down together if their sum exceeds the total
 *   limit; then each held within HEATER_RATE_MW_PER_S of its last value (no current steps on the 5 V rail); then,
 *   if a lowered total limit leaves the rate-limited sum above it, all of them scaled down to it at once (the total is
 *   a ceiling: on USB-C power it is what the source can give, app.c)
 *   I += Ki e dt, unless the output is limited in the direction the error pushes (conditional integration, the
 *   anti-windup), and I is kept within 0 .. the group's maximum.
 * A loop that is told not to run drops to zero at once (no rate limit on the way to off) and forgets its integral. */
#include "heater.h"
#include "config.h"
#include "gen/heater_params.h"

static const float kp0[HEATER_N] = HEATER_KP_MW_PER_C;
static const float ki0[HEATER_N] = HEATER_KI_MW_PER_CS;
static float integ[HEATER_N];
static float out[HEATER_N];
static float demand;

void heater_init(void)
{
    for (int k = 0; k < HEATER_N; k++)
        integ[k] = out[k] = 0.0f;
    demand = 0.0f;
}

void heater_reset(int k)
{
    integ[k] = 0.0f;
    out[k] = 0.0f;
}

static float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

void heater_step(const heater_in_t *in)
{
    float e[HEATER_N], u[HEATER_N], want[HEATER_N], sum = 0.0f;
    float g = (float)in->gain_pct / 100.0f;
    float step = HEATER_RATE_MW_PER_S * in->dt_s;

    for (int k = 0; k < HEATER_N; k++) {
        if (!in->run[k]) {
            heater_reset(k);
            e[k] = u[k] = want[k] = 0.0f;
            continue;
        }
        e[k] = (float)(in->setpoint_c100 - in->t_c100[k]) / 100.0f;
        u[k] = kp0[k] * g * e[k] + integ[k];
        want[k] = clampf(u[k], 0.0f, (float)in->group_max_mw[k]);
        sum += want[k];
    }
    demand = sum;
    if (sum > (float)in->total_max_mw && sum > 0.0f) {
        float scale = (float)in->total_max_mw / sum;
        for (int k = 0; k < HEATER_N; k++)
            want[k] *= scale;
    }
    float p[HEATER_N], ptot = 0.0f;
    for (int k = 0; k < HEATER_N; k++) {
        p[k] = in->run[k] ? clampf(want[k], out[k] - step, out[k] + step) : 0.0f;
        ptot += p[k];
    }
    if (ptot > (float)in->total_max_mw && ptot > 0.0f) {       /* the ceiling: a cap that fell faster than the rate */
        float scale = (float)in->total_max_mw / ptot;
        for (int k = 0; k < HEATER_N; k++)
            p[k] *= scale;
    }
    for (int k = 0; k < HEATER_N; k++) {
        if (!in->run[k])
            continue;
        int held_high = p[k] < u[k] - 1e-3f && e[k] > 0.0f;
        int held_low = p[k] > u[k] + 1e-3f && e[k] < 0.0f;
        if (!held_high && !held_low)
            integ[k] = clampf(integ[k] + ki0[k] * g * e[k] * in->dt_s, 0.0f, (float)in->group_max_mw[k]);
        out[k] = p[k];
    }
}

float heater_total_mw(void)
{
    float t = 0.0f;
    for (int k = 0; k < HEATER_N; k++)
        t += out[k];
    return t;
}

float heater_demand_mw(void) { return demand; }

int heater_limit(float total_max_mw)
{
    float t = heater_total_mw();
    if (t <= total_max_mw || t <= 0.0f)
        return 0;
    float scale = total_max_mw > 0.0f ? total_max_mw / t : 0.0f;
    for (int k = 0; k < HEATER_N; k++)
        out[k] *= scale;
    return 1;
}

float heater_mw(int k) { return out[k]; }
float heater_integral(int k) { return integ[k]; }

static float clamp_cap(float mw)
{
    return mw < 0.0f ? 0.0f : (mw > (float)HEATER_MAX_MW_LIMIT ? (float)HEATER_MAX_MW_LIMIT : mw);
}

uint16_t heater_fuse_in_limit_ma(int16_t t_c100, int t_ok)
{
    static const int16_t tc[] = FUSE_IN_T_C;
    static const uint16_t k_pm[] = FUSE_IN_RERATE_PERMILLE;
    const int n = (int)(sizeof tc / sizeof tc[0]);
    float t = t_ok ? (float)t_c100 / 100.0f : (float)FUSE_IN_FALLBACK_C;
    float k;
    if (t <= (float)tc[0]) {
        k = k_pm[0];
    } else if (t >= (float)tc[n - 1]) {                  /* held at the curve's last (70 C) point */
        k = k_pm[n - 1];
    } else {
        int j = 1;
        while (t > (float)tc[j])
            j++;
        k = (float)k_pm[j - 1] + ((float)k_pm[j] - (float)k_pm[j - 1]) * (t - (float)tc[j - 1])
                                 / (float)(tc[j] - tc[j - 1]);
    }
    float ma = (float)FUSE_IN_RATED_MA * (float)FUSE_IN_CONT_PCT / 100.0f * (float)FUSE_IN_PCT / 100.0f * k / 1000.0f;
    return (uint16_t)(ma + 0.5f);
}

float heater_fuse_in_target_mw(float heat_mw, uint32_t i_lim_ma, int32_t i_in_ma, uint32_t v_in_mv)
{
    float di = (float)i_lim_ma - (float)FUSE_IN_HYST_MA / 2.0f - (float)i_in_ma;
    return clamp_cap(heat_mw + di * (float)v_in_mv / 1000.0f * (float)FUSE_IN_EFF_PCT / 100.0f);
}

float heater_fuse_in_fallback_mw(uint32_t i_lim_ma, int32_t p_board_mw)
{
    return clamp_cap((float)FUSE_IN_EFF_PCT / 100.0f * (float)FUSE_IN_FALLBACK_VIN_MV * (float)i_lim_ma / 1000.0f
                     - (float)p_board_mw);
}

uint16_t heater_usb_attached_cap_mw(int32_t i5_ma, int i5_ok)
{
    float i = (float)(i5_ok ? i5_ma : USB_ATTACHED_I5V_FALLBACK_MA);
    return (uint16_t)(clamp_cap(((float)USB_I_LIMIT_MA - i) * (float)USB_ATTACHED_V_MV / 1000.0f) + 0.5f);
}
