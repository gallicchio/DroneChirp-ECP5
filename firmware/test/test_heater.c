/* test_heater.c - the whole heater chain on the thermal model: TMP117 driver -> four PI loops -> PWM -> the heater
 * groups' power (the current loop's model: duty x full scale x 5 V) -> the lumped 4-node model of the zone made by
 * tools/heater_design.py from sim/thermal_layout.py's model of the chosen layout (test/gen/thermal_model.h).  Each
 * group's heat divides by current between its five resistors (KR P^2) and its pass transistor (the rest); the heater current
 * follows its set point through the schematic's 2-pole filter (16.9 k / 1 uF / 16.9 k / 1 uF || 4.7 k) and reaches
 * its sensor after the diffusion lag.  From cold to the set point, then a 10 C ambient drop. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "t.h"
#include "sim.h"
#include "app.h"
#include "config.h"
#include "regs.h"
#include "heater.h"
#include "monitor.h"
#include "sim_sensors.h"
#include "gen/thermal_model.h"

_Static_assert(TM_NG == HEATER_N, "the thermal model and the firmware must have the same number of loops");
_Static_assert(TM_P_TOTAL_MAX_MW == HEATER_MAX_MW_DEFAULT, "the model was designed for the firmware's budget");

typedef struct {
    int c;              /* the case */
    double L[TM_NG][TM_NG];     /* inverse of Meq = GR 5/6 + GQ/6, W/K */
    double C[TM_NG], lag[TM_NG];
    double T[TM_NG], q[TM_NG];  /* node temperatures; each group's lagged power, W */
    double T0[TM_NG];   /* no-heater temperatures (ambient and the parts' own heat) */
    double peak_total_mw, peak_group_mw, last_total_mw;
    double f1[TM_NG], f2[TM_NG];   /* the set-point filter's two capacitor voltages, scaled to mW at the output */
} plant_t;

static plant_t pl;
static int boot_blank;              /* setup() boots a new board (blank CAL flash) instead of one in service */

/* Gauss-Jordan with partial pivoting; returns 0 if singular */
static int inv_n(const double a_in[TM_NG][TM_NG], double o[TM_NG][TM_NG])
{
    double a[TM_NG][2 * TM_NG];
    for (int i = 0; i < TM_NG; i++)
        for (int j = 0; j < 2 * TM_NG; j++)
            a[i][j] = j < TM_NG ? a_in[i][j] : (j - TM_NG == i);
    for (int col = 0; col < TM_NG; col++) {
        int piv = col;
        for (int r = col + 1; r < TM_NG; r++)
            if (fabs(a[r][col]) > fabs(a[piv][col]))
                piv = r;
        if (fabs(a[piv][col]) < 1e-12)
            return 0;
        for (int j = 0; j < 2 * TM_NG; j++) {
            double t = a[col][j];
            a[col][j] = a[piv][j];
            a[piv][j] = t;
        }
        double d = a[col][col];
        for (int j = 0; j < 2 * TM_NG; j++)
            a[col][j] /= d;
        for (int r = 0; r < TM_NG; r++) {
            if (r == col)
                continue;
            double f = a[r][col];
            for (int j = 0; j < 2 * TM_NG; j++)
                a[r][j] -= f * a[col][j];
        }
    }
    for (int i = 0; i < TM_NG; i++)
        for (int j = 0; j < TM_NG; j++)
            o[i][j] = a[i][TM_NG + j];
    return 1;
}

static double temp_hook(int k, void *ctx)
{
    (void)ctx;
    return pl.T[k];
}

static void tick(void)
{
    /* the plant, integrated each millisecond */
    const double dt = 1e-3;
    double tot = 0;
    const double r1 = tm_pwm_filter[0], c1 = tm_pwm_filter[1], r2 = tm_pwm_filter[2], c2 = tm_pwm_filter[3];
    const double r3 = tm_pwm_filter[4], g = r3 / (r1 + r2 + r3);
    for (int k = 0; k < TM_NG; k++) {
        double p = sim_heater_mw(k);       /* the gated PWM's power, before the filter */
        tot += p;
        if (p > pl.peak_group_mw)
            pl.peak_group_mw = p;
        for (int i = 0; i < 4; i++) {      /* the ladder, in 0.25 ms steps */
            const double h = dt / 4, vin = p / g;
            double d1 = ((vin - pl.f1[k]) / r1 - (pl.f1[k] - pl.f2[k]) / r2) / c1;
            double d2 = ((pl.f1[k] - pl.f2[k]) / r2 - pl.f2[k] / r3) / c2;
            pl.f1[k] += d1 * h;
            pl.f2[k] += d2 * h;
        }
        pl.q[k] += (pl.f2[k] / 1000.0 - pl.q[k]) * dt / pl.lag[k];
    }
    pl.last_total_mw = tot;
    if (tot > pl.peak_total_mw)
        pl.peak_total_mw = tot;
    /* the plate's steady state for the lagged powers, then each node relaxes towards it */
    double ss[TM_NG], dT[TM_NG];
    for (int i = 0; i < TM_NG; i++) {
        ss[i] = pl.T0[i];
        for (int j = 0; j < TM_NG; j++) {
            double pr = TM_KR_PER_W * pl.q[j] * pl.q[j];
            ss[i] += tm_cases[pl.c].GR[i][j] * pr + tm_cases[pl.c].GQ[i][j] * (pl.q[j] - pr);
        }
    }
    for (int i = 0; i < TM_NG; i++) {
        double flow = 0;
        for (int j = 0; j < TM_NG; j++)
            flow += pl.L[i][j] * (ss[j] - pl.T[j]);
        dT[i] = flow / pl.C[i] * dt;
    }
    for (int i = 0; i < TM_NG; i++)
        pl.T[i] += dT[i];
}

static int case_named(const char *s)
{
    for (int c = 0; c < TM_NCASES; c++)
        if (strstr(tm_cases[c].name, s))
            return c;
    return 0;
}

static void setup(int c, double lag_x, double c_x)
{
    double Meq[TM_NG][TM_NG];
    memset(&pl, 0, sizeof pl);
    pl.c = c;
    for (int i = 0; i < TM_NG; i++)
        for (int j = 0; j < TM_NG; j++)
            Meq[i][j] = tm_cases[c].GR[i][j] * 5.0 / 6.0 + tm_cases[c].GQ[i][j] / 6.0;
    CHECK(inv_n(Meq, pl.L));
    for (int k = 0; k < TM_NG; k++) {
        pl.T0[k] = tm_cases[c].T0[k];
        pl.C[k] = tm_C[k] * c_x;
        pl.lag[k] = tm_lag_s[k] * lag_x;
        pl.T[k] = pl.T0[k];
    }
    sim_reset();
    if (boot_blank)
        sim_cal_blank();
    app_init();
    /* U1413 at the model's temperature beside F1301 in this case (sim/thermal_layout.py on the accepted layout, the
     * cover's model; docs/THERMAL.md 7): F1301's input-current cap (config.h) follows it.  On the sim's 12 V pack it
     * never binds here */
    senv.tmpx_c[FUSE_IN_TMPX_K] = strstr(tm_cases[c].name, "prop wash") ? 9.3
                                : strstr(tm_cases[c].name, "hot day") ? 48.8 : 31.1;
    sim_temp_hook = temp_hook;
    sim_tick_hook = tick;
    sim_run_ms(30);                             /* R_GA read: the pod answers on the bus */
}

typedef struct { double overshoot, settled_err, step_peak, final_err; int crossings; int zone_ok; } result_t;

static int all_regulate(const int *reg)
{
    for (int k = 0; k < TM_NG; k++)
        if (!reg[k])
            return 0;
    return 1;
}

/* (2026-12-18) config.h's "a loop at its floor or its limit" (app.c) on the model's steady-state powers p_w (W): a loop
 * under HEATER_FLOOR_MW or over HEATER_LIMIT_PCT % of its group, or the four over that share of the default cap.  A loop
 * can regulate in the model and still sit under the floor: the frozen placement's hot day, loops 1 and 2 at 42 and
 * 28 mW. */
static int floor_or_limit(const double *p_w)
{
    double tot = 0.0;
    for (int k = 0; k < TM_NG; k++) {
        double mw = p_w[k] * 1e3;
        tot += mw;
        if (mw < HEATER_FLOOR_MW || mw * 100.0 > (double)HEATER_GROUP_MAX_MW * HEATER_LIMIT_PCT)
            return 1;
    }
    return tot * 100.0 > (double)HEATER_MAX_MW_DEFAULT * HEATER_LIMIT_PCT;
}

static int none_regulate(const int *reg)
{
    for (int k = 0; k < TM_NG; k++)
        if (reg[k])
            return 0;
    return 1;
}

/* the loops the model says can hold 65 C (tools/heater_design.py: the steady state within 0..2 W a group and the
 * 6.5 W total), at the case's air and 10 C colder */
static result_t run_case(int c, double lag_x, double c_x, int verbose)
{
    result_t r = { -1e9, 0, 0, 0, 0, 0 };
    const int *ok = tm_cases[c].reg, *ok2 = tm_cases[c].reg_drop;
    setup(c, lag_x, c_x);
    /* 90 min from cold, sampled every 10 s */
    for (int s = 0; s < 540; s++) {
        sim_run_ms(10000);
        for (int k = 0; k < TM_NG; k++) {
            if (!ok[k])
                continue;
            if (pl.T[k] - 65.0 > r.overshoot)
                r.overshoot = pl.T[k] - 65.0;
            if (s >= 480 && fabs(pl.T[k] - 65.0) > r.settled_err)
                r.settled_err = fabs(pl.T[k] - 65.0);
        }
    }
    r.zone_ok = (pod_reg16(REG_STATUS) & ST_ZONE_OK) != 0;
    /* the air drops 10 C */
    for (int k = 0; k < TM_NG; k++)
        pl.T0[k] -= 10.0;
    double last[TM_NG] = { 0 };
    for (int s = 0; s < 540; s++) {
        sim_run_ms(10000);
        for (int k = 0; k < TM_NG; k++) {
            if (!ok2[k])
                continue;
            double e = pl.T[k] - 65.0;
            if (fabs(e) > r.step_peak)
                r.step_peak = fabs(e);
            if (s >= 420) {                     /* the last 20 min */
                if (fabs(e) > r.final_err)
                    r.final_err = fabs(e);
            }
            if (s >= 180 && fabs(e) > 0.03) {   /* sign changes of a visible error after the first 30 min */
                if (last[k] != 0 && (e > 0) != (last[k] > 0))
                    r.crossings++;
                last[k] = e;
            }
        }
    }
    if (verbose)
        printf("    %-26s lag x%.0f C x%.1f: overshoot %+.3f C, settled +-%.4f C, 10 C drop: %s peak %.3f C, final "
               "+-%.4f C, crossings %d; peak power %.0f mW total, %.0f mW in a group, %.0f mW at the end\n",
               tm_cases[c].name, lag_x, c_x, r.overshoot, r.settled_err,
               none_regulate(ok2) ? "(no loop can hold: the budget is spent)" : "", r.step_peak, r.final_err,
               r.crossings, pl.peak_total_mw, pl.peak_group_mw, pl.last_total_mw);
    return r;
}

static void t_closed_loop(void)
{
    for (int c = 0; c < TM_NCASES; c++) {
        int hot = strstr(tm_cases[c].name, "hot day") != NULL;
        result_t r = run_case(c, 1.0, 1.0, 1);
        /* on the hot day the zone starts 7-12 C below the set point and the loops' warm-up overshoots ~1.2 C */
        CHECK(r.overshoot < (hot ? 1.5 : 0.5));
        CHECK(r.settled_err < 0.05);
        CHECK(r.step_peak < 2.0);
        CHECK(r.final_err < 0.05);
        CHECK(r.crossings <= 2);
        CHECK(pl.peak_total_mw <= HEATER_MAX_MW_DEFAULT * 1.01);
        CHECK(pl.peak_group_mw <= HEATER_GROUP_MAX_MW * 1.01);
        CHECK_EQ(pod_reg16(REG_STATUS) & ST_OVERTEMP, 0);
        if (all_regulate(tm_cases[c].reg))
            CHECK(r.zone_ok);
        /* where 10 C colder needs more than the budget (prop wash at 0 C uses all 6.5 W), the firmware holds the
         * groups at the total limit, no more */
        if (none_regulate(tm_cases[c].reg_drop))
            CHECK(pl.last_total_mw > HEATER_MAX_MW_DEFAULT * 0.97 && pl.last_total_mw <= HEATER_MAX_MW_DEFAULT * 1.01);
    }
    /* every loop runs: each group's heater, PWM channel 4 included, carries current at the set point */
    setup(case_named("prop wash"), 1.0, 1.0);
    sim_run_ms(90 * 60 * 1000);
    for (int k = 0; k < HEATER_N; k++) {
        CHECK(sim_pwm(k) > 0);
        CHECK_NEAR(pod_reg16(REG_HEATER_MW + 2 * k), tm_cases[pl.c].p_w[k] * 1000.0, 120.0);
        CHECK_NEAR(pod_reg16(REG_HEATER_MA_K(k)), sim_heater_mw(k) / 5.0, 3);
        CHECK_NEAR((int16_t)pod_reg16(REG_TEMP + 2 * k), 6500, 2);
    }
}

static void t_robustness(void)
{
    /* the model's dead time three times longer, and half or double the heat capacity: still no oscillation, in the
     * design case (whose drop cannot be held) and in the lab (whose drop can) */
    static const double v[3][2] = { { 3.0, 1.0 }, { 2.0, 0.5 }, { 1.0, 2.0 } };
    static const char *const cases[2] = { "prop wash", "lab" };
    for (int n = 0; n < 2; n++) {
        for (int i = 0; i < 3; i++) {
            result_t r = run_case(case_named(cases[n]), v[i][0], v[i][1], 1);
            CHECK(r.settled_err < 0.05);
            CHECK(r.final_err < 0.05);
            CHECK(r.crossings <= 2);
            CHECK(r.overshoot < 1.5);
        }
    }
}

static void t_limits(void)
{
    /* a 3 W total limit is respected from cold, and the rate limit holds the steps */
    setup(case_named("prop wash"), 1.0, 1.0);
    CHECK_EQ(pod_reg16(REG_HEATER_MAX_MW), HEATER_MAX_MW_DEFAULT);
    pod_wreg16(REG_HEATER_MAX_MW, 3000);
    double prev[TM_NG] = { 0 }, worst = 0;
    for (int s = 0; s < 4 * 600; s++) {         /* 10 min in 250 ms steps */
        sim_run_ms(250);
        double tot = 0;
        for (int k = 0; k < TM_NG; k++) {
            double p = sim_heater_mw(k);
            tot += p;
            if (fabs(p - prev[k]) > worst)
                worst = fabs(p - prev[k]);
            prev[k] = p;
        }
        CHECK(tot <= 3000.0 * 1.01);
    }
    CHECK(worst <= 200.0 * 0.25 * 1.1 + 2.0);    /* 200 mW/s, one 250 ms step, PWM rounding */
    /* the limit itself: up to HEATER_MAX_MW_LIMIT (this board: 9000 mW), no more */
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_HEATER_MAX_MW, HEATER_MAX_MW_LIMIT + 1);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_HEATER_MAX_MW), 3000);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 1);
    pod_wreg16(REG_HEATER_MAX_MW, 6500);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_HEATER_MAX_MW), 6500);
    /* the gain register scales the loops: 0 % is refused, 50 % accepted */
    bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_HEATER_GAIN_PCT, 0);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 1);
    pod_wreg16(REG_HEATER_GAIN_PCT, 50);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_HEATER_GAIN_PCT), 50);
}

/* F1301's input-current cap (config.h "F1301"): the re-rated limit at the curve's points and between them, the target
 * and the fallback; then the app on a 2S pack at maximum board load: in prop wash (the design case) it does not bind;
 * with F1301 warm (62 C, the hottest modelled case) the drone current (U1302) rises to the limit and no further, follows
 * a hotter fuse and a heavier board at once, and with U1413 silent falls back to the 70 C point; without U1302, the
 * fixed estimate from +5V_BUCK.  The expectations come from the fitted part's constants (FUSE_IN_PART) */
static double lim_at(double t_c) { return heater_fuse_in_limit_ma((int16_t)lround(t_c * 100.0), 1); }

static void t_fuse_in(void)
{
    static const int16_t tc[] = FUSE_IN_T_C;
    static const uint16_t kpm[] = FUSE_IN_RERATE_PERMILLE;
    const int n = (int)(sizeof tc / sizeof tc[0]);
    const double base = FUSE_IN_PCT / 100.0 * FUSE_IN_CONT_PCT / 100.0 * FUSE_IN_RATED_MA;   /* at 25 C */
    for (int k = 0; k < n; k++)
        CHECK_NEAR(lim_at(tc[k]), base * kpm[k] / 1000.0, 0.6);
    CHECK_NEAR(lim_at(25.0), base, 0.6);
    CHECK_EQ(lim_at(90.0), lim_at(tc[n - 1]));                           /* held at the curve's last (70 C) point */
    CHECK_EQ(lim_at(-60.0), lim_at(tc[0]));                              /* and at its first */
    CHECK_NEAR(lim_at(45.0), base * (kpm[4] + kpm[5]) / 2000.0, 0.6);    /* between 40 and 50 C */
    CHECK_EQ(heater_fuse_in_limit_ma(2500, 0), lim_at(FUSE_IN_FALLBACK_C));   /* U1413 unreadable */
#if FUSE_IN_PART == 437 || FUSE_IN_PART == 3413
    CHECK_EQ(lim_at(25.0), 4200);                                        /* 0.7 x 0.75 x 8 A */
    CHECK_EQ(lim_at(70.0), FUSE_IN_PART == 437 ? 3654 : 3444);           /* x 0.870; x 0.820 */
    /* the coordinator's sizing: maximum load and a 9 W warm-up at 6.0 V, 4.50 A, under 0.75 x 8 A x K(62 C) */
    CHECK(4500.0 < lim_at(62.0) / (FUSE_IN_PCT / 100.0));
#endif
    /* the target: the heaters now, plus the room to the band's middle at the input's voltage and FUSE_IN_EFF_PCT */
    CHECK_NEAR(heater_fuse_in_target_mw(3000.0f, 2625, 2000, 6000), 3000.0 + 575.0 * 6.0 * 0.85, 0.5);
    CHECK_NEAR(heater_fuse_in_target_mw(5000.0f, 2625, 3000, 6000), 5000.0 - 425.0 * 6.0 * 0.85, 0.5);
    CHECK_EQ(heater_fuse_in_target_mw(1000.0f, 2100, 3500, 6000), 0.0f);               /* nothing left */
    CHECK_EQ(heater_fuse_in_target_mw(8000.0f, 2625, 500, 25000), (float)HEATER_MAX_MW_LIMIT);   /* 6S: the 9 W cap */
    CHECK_NEAR(heater_fuse_in_fallback_mw(2625, 8000), 0.85 * 6.0 * 2625.0 - 8000.0, 0.5);
    CHECK_EQ(heater_fuse_in_fallback_mw(2100, 12000), 0.0f);

    /* the app: a 2S pack sagged to 6.1 V (6.0 V is the LM74800's off point), the board at docs/POWER_BUDGET.md's maximum
     * (+5V 2.86 A), prop wash from cold (the loops want every watt) */
    setup(case_named("prop wash"), 1.0, 1.0);
    env.vin_mv = 6100;
    env.i5_base_ma = 2860;
    double peak = 0, last = 0;
    for (int s = 0; s < 4 * 180; s++) {         /* 3 min in 250 ms steps: past the rate limit's ramp */
        sim_run_ms(250);
        last = sim_vin_ma();
        if (last > peak)
            peak = last;
    }
    double heat = 0;
    for (int k = 0; k < TM_NG; k++)
        heat += sim_heater_mw(k);
    printf("    2S at 6.1 V, maximum load, prop wash, F1301 at 9.3 C: limit %.0f mA, peak %.0f mA, %.2f W of heat\n",
           lim_at(9.3), peak, heat / 1000.0);
#if FUSE_IN_PART == 437 || FUSE_IN_PART == 3413
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), HEATER_MAX_MW_LIMIT);        /* the design case: no cut */
    CHECK(peak <= lim_at(9.3));
#endif
    /* F1301 warm (U1413 at 62 C) with the loops still wanting every watt: held at the limit */
    senv.tmpx_c[FUSE_IN_TMPX_K] = 62.0;
    double lim = lim_at(62.0);
    peak = 0;
    for (int s = 0; s < 4 * 60; s++) {
        sim_run_ms(250);
        last = sim_vin_ma();
        if (s > 4 * 3 && last > peak)           /* past the first sensor cycle and the cut */
            peak = last;
    }
    heat = 0;
    for (int k = 0; k < TM_NG; k++)
        heat += sim_heater_mw(k);
    printf("    ... F1301 at 62 C: limit %.0f mA, peak %.0f mA, held at %.0f mA with %.2f W of heat\n",
           lim, peak, last, heat / 1000.0);
    CHECK(peak <= lim + 20.0);
    CHECK(last >= lim - FUSE_IN_HYST_MA - 30.0 && last <= lim);
    CHECK(heat > 2000.0 && heat < HEATER_MAX_MW_DEFAULT - 1000.0);        /* the cap binds, the heaters still run */
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), pod_reg16(REG_HEATER_CAP_MW));
    CHECK(pod_reg16(REG_HEATER_CAP_MW) < HEATER_MAX_MW_LIMIT);
    /* warmer still, 75 C (U1413 reads every 1 s): under the new limit within two sensor cycles and a telemetry one */
    senv.tmpx_c[FUSE_IN_TMPX_K] = 75.0;
    lim = lim_at(75.0);
    int t_under = -1;
    for (int t = 0; t < 4000; t++) {
        sim_run_ms(1);
        if (t_under < 0 && sim_vin_ma() <= lim)
            t_under = t;
    }
    CHECK(t_under >= 0 && t_under <= 2 * 1000 + MON_PERIOD_MS + 50);
    CHECK(sim_vin_ma() <= lim);
    /* the board's own load steps up 0.3 A: the heaters give it back on the next telemetry cycle.  The step comes at a
     * cycle's end (a step at an arbitrary phase met a simulated cycle of about 175 ms, so its bound held only for some
     * phases; U1204's reads since 2026-11-27 moved the phase) */
    uint32_t mc0 = monitor_cycles();
    for (int t = 0; t < 1000 && monitor_cycles() == mc0; t++)
        sim_run_ms(1);
    env.i5_base_ma += 300;
    t_under = -1;
    for (int t = 0; t < 2000; t++) {
        sim_run_ms(1);
        if (t_under < 0 && sim_vin_ma() <= lim)
            t_under = t;
    }
    printf("    +0.3 A of board load: the drone current back under the limit after %d ms\n", t_under);
    CHECK(t_under >= 0 && t_under <= MON_PERIOD_MS + 50);
    sim_run_ms(5000);
    CHECK(sim_vin_ma() <= lim);
    env.i5_base_ma -= 300;
    /* U1413 silent: the 70 C point */
    senv.nak[SIM_S_TMPX0 + FUSE_IN_TMPX_K] = 1;
    sim_run_ms(20000);
    CHECK(sim_vin_ma() <= heater_fuse_in_limit_ma(0, 0) + 1.0);
    CHECK(sim_vin_ma() >= heater_fuse_in_limit_ma(0, 0) - FUSE_IN_HYST_MA - 30.0);
    senv.nak[SIM_S_TMPX0 + FUSE_IN_TMPX_K] = 0;
    /* U1302 silent (the source from +5V_BUCK): the fixed estimate at FUSE_IN_FALLBACK_VIN_MV, from +5V_BUCK's power */
    sim_run_ms(5000);
    env.mon_nak[MON_U1302] = 1;
    sim_run_ms(10000);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    double fb = heater_fuse_in_fallback_mw(heater_fuse_in_limit_ma(7500, 1), (int32_t)(env.v5buck_mv * sim_buck_ma() / 1000.0));
    CHECK_NEAR(pod_reg16(REG_SOURCE_CAP_MW), fb, 15.0);
    heat = 0;
    for (int k = 0; k < TM_NG; k++)
        heat += sim_heater_mw(k);
    CHECK(heat <= fb + 10.0);
    env.mon_nak[MON_U1302] = 0;
    /* on a 4S pack (12 V) the same board and fuse never bind: the 9 W cap */
    env.vin_mv = 12000;
    sim_run_ms(30000);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), HEATER_MAX_MW_LIMIT);
}

static uint16_t hs(void) { return pod_reg16(REG_HEAT_STATE); }
static double pwm_total(void)
{
    double p = 0;
    for (int k = 0; k < HEATER_N; k++)
        p += sim_heater_mw(k);
    return p;
}

static void t_power_up_default(void)
{
    /* a new board (blank CAL flash): the heaters wait for a command, so a first power-up draws the board's own
     * current and nothing else (the coordinator, 2026-12-01) */
    boot_blank = 1;
    setup(case_named("lab"), 1.0, 1.0);
    boot_blank = 0;
    sim_run_ms(60000);
    CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_DEFAULT);
    CHECK_EQ(pod_reg16(REG_CONTROL) & CTL_HEATERS_ON, 0);
    CHECK_EQ(pl.peak_total_mw, 0.0);
    CHECK_EQ(pod_reg16(REG_STATUS) & (ST_WARMUP | ST_ZONE_OK | ST_HEATER_FAULT), 0);
    CHECK_EQ(hs() & (HS_AUTOSTART | HS_AT_LIMIT | HS_READY), 0);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_CAL);
    CHECK_EQ(sim_led(PIN_LED_HEAT), 0);
    CHECK_EQ((int16_t)pod_reg16(REG_SETPOINT), SETPOINT_DEFAULT_C100);
    /* commanded, they warm the zone up as before */
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(2000);
    CHECK(pod_reg16(REG_STATUS) & ST_WARMUP);
    CHECK(pwm_total() > 1000.0);
    sim_run_ms(30 * 60 * 1000);
    CHECK(pod_reg16(REG_STATUS) & ST_ZONE_OK);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_WARMUP, 0);
    /* bring-up sets the stored flag once the board is proven: the next power-up starts them itself */
    pod_wreg16(REG_CAL + CAL_HEAT_AUTO, CAL_HEAT_AUTO_ON);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_CAL_SAVE);
    sim_run_ms(50);
    CHECK(hs() & HS_AUTOSTART);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_CAL, 0);
    sim_mcu_reset(RESET_CAUSE_POWER);
    CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_RUN);
    sim_run_ms(3000);
    CHECK(hs() & HS_AUTOSTART);
    /* and any other value of the flag, an erased FFFFh included, does not */
    static const uint16_t off[] = { 0x0000, 0xFFFF, 0x0002, 0x0101 };
    for (unsigned i = 0; i < sizeof off / sizeof off[0]; i++) {
        pod_wreg16(REG_CAL + CAL_HEAT_AUTO, off[i]);
        pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_CAL_SAVE);
        sim_run_ms(50);
        sim_mcu_reset(RESET_CAUSE_POWER);
        CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_DEFAULT);
        pl.peak_total_mw = 0;
        sim_run_ms(5000);
        CHECK_EQ(pl.peak_total_mw, 0.0);
        CHECK_EQ(hs() & HS_AUTOSTART, 0);
    }
}

static void t_setpoint(void)
{
    /* the set point per campaign (review A12; config.h): limits, taken only with the outputs off, the warm-up again,
     * the stored value, and the calibration's tag */
    setup(case_named("lab"), 1.0, 1.0);
    sim_run_ms(25 * 60 * 1000);
    CHECK(pod_reg16(REG_STATUS) & ST_ZONE_OK);
    CHECK_EQ(hs() & (HS_CAL_MISMATCH | HS_CAL_UNTAGGED), 0);    /* calibrated at 65.00 C, flown at 65.00 C */
    /* a hot-day campaign: 68 C */
    uint16_t bw = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_SETPOINT, 6800);
    sim_run_ms(1000);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 6800);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bw);
    CHECK(pod_reg16(REG_STATUS) & ST_WARMUP);                   /* the warm-up starts again */
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_ZONE_OK, 0);
    CHECK(hs() & HS_CAL_MISMATCH);                              /* the calibration was taken at 65 C */
    CHECK_EQ(hs() & (HS_CAL_UNTAGGED | HS_READY), 0);
    sim_run_ms(20 * 60 * 1000);
    CHECK(pod_reg16(REG_STATUS) & ST_ZONE_OK);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_WARMUP, 0);
    for (int k = 0; k < HEATER_N; k++)
        CHECK_NEAR(pl.T[k], 68.0, 0.05);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_OVERTEMP, 0);
    /* the limits: 25.00 to 70.00 C */
    static const uint16_t bad[] = { 2499, 7001, 8000, 0, 0xFFFF, 0x8000 };
    for (unsigned i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        bw = pod_reg16(REG_BAD_WRITES);
        pod_wreg16(REG_SETPOINT, bad[i]);
        sim_run_ms(2);
        CHECK_EQ(pod_reg16(REG_SETPOINT), 6800);
        CHECK_EQ(pod_reg16(REG_BAD_WRITES), bw + 1);
    }
    pod_wreg16(REG_SETPOINT, 2500);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 2500);
    pod_wreg16(REG_SETPOINT, 7000);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 7000);
    /* not with the outputs on: it would void the calibration under a map */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    bw = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_SETPOINT, 6500);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 7000);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bw + 1);
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    pod_wreg16(REG_SETPOINT, 6500);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 6500);
    /* the calibration's tag: within 0.10 C or flagged; none recorded is flagged too */
    static const struct { int16_t sp; int mismatch; } tol[] = {
        { 6500, 0 }, { 6510, 0 }, { 6511, 1 }, { 6490, 0 }, { 6489, 1 }, { 6800, 1 }, { 6500, 0 },
    };
    for (unsigned i = 0; i < sizeof tol / sizeof tol[0]; i++) {
        pod_wreg16(REG_SETPOINT, (uint16_t)tol[i].sp);
        sim_run_ms(3);
        CHECK_EQ((hs() & HS_CAL_MISMATCH) != 0, tol[i].mismatch);
        CHECK_EQ(hs() & HS_CAL_UNTAGGED, 0);
    }
    pod_wreg16(REG_CAL + CAL_AT_SETPOINT, 0xFFFF);
    sim_run_ms(3);
    CHECK_EQ(hs() & (HS_CAL_MISMATCH | HS_CAL_UNTAGGED), HS_CAL_MISMATCH | HS_CAL_UNTAGGED);
    /* a calibration taken at 68 C, the set point stored for the campaign: the next power-up flies it */
    pod_wreg16(REG_CAL + CAL_AT_SETPOINT, 6800);
    pod_wreg16(REG_CAL + CAL_SETPOINT, 6800);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_CAL_SAVE);
    sim_run_ms(50);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 6500);                    /* storing does not move the one in use */
    CHECK(hs() & HS_CAL_MISMATCH);
    sim_mcu_reset(RESET_CAUSE_POWER);
    sim_run_ms(100);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 6800);
    CHECK_EQ(hs() & (HS_CAL_MISMATCH | HS_CAL_UNTAGGED), 0);
    /* a stored value outside the limits is not taken */
    pod_wreg16(REG_CAL + CAL_SETPOINT, 8000);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_CAL_SAVE);
    sim_run_ms(50);
    sim_mcu_reset(RESET_CAUSE_POWER);
    sim_run_ms(100);
    CHECK_EQ(pod_reg16(REG_SETPOINT), SETPOINT_DEFAULT_C100);
}

static void t_ready_to_map(void)
{
    /* "a loop at its floor or limit" and "ready to map" (T1; config.h), from a cold start in the lab's air */
    setup(case_named("lab"), 1.0, 1.0);
    sim_run_ms(30000);
    CHECK(hs() & HS_AT_LIMIT);                                  /* warming up: every group at its full scale */
    CHECK_EQ(hs() & HS_READY, 0);
    int t_zone = -1, t_free = -1, t_g[4] = { -1, -1, -1, -1 };
    for (int sec = 30; sec < 40 * 60; sec++) {
        sim_run_ms(1000);
        uint16_t h = hs();
        if (t_zone < 0 && (pod_reg16(REG_STATUS) & ST_ZONE_OK))
            t_zone = sec;
        if (t_free < 0 && !(h & HS_AT_LIMIT))
            t_free = sec;
        for (unsigned g = 1; g <= 3; g++)
            if (t_g[g] < 0 && HS_GRADE(h) >= g)
                t_g[g] = sec;
        CHECK_EQ((h & HS_READY) != 0, HS_GRADE(h) != 0);
    }
    printf("    lab, from cold: in the band at %d s, no loop at a limit from %d s, ready to map at %d s (3e-4: %d s, "
           "1e-4: %d s)\n", t_zone, t_free, t_g[1], t_g[2], t_g[3]);
    CHECK(t_zone > 0 && t_free > 0 && t_g[1] > 0 && t_g[2] > 0 && t_g[3] > 0);
    CHECK(t_g[1] >= t_zone + HEATER_READY_S);                   /* the whole window inside the band */
    CHECK(t_g[1] >= t_free);
    CHECK(t_g[2] >= t_zone + HEATER_READY2_S && t_g[2] >= t_g[1]);
    CHECK(t_g[3] >= t_g[2] + HEATER_READY2_S);
    CHECK(t_g[3] < 30 * 60);
    /* the air drops 3 C: the loops hold the band, but the heaters' total moves, and "ready" goes until it is steady */
    double before = pl.last_total_mw;
    for (int k = 0; k < TM_NG; k++)
        pl.T0[k] -= 3.0;
    int t_lost = -1, t_back = -1, zone_lost = 0;
    for (int sec = 0; sec < 15 * 60; sec++) {
        sim_run_ms(1000);
        if (!(pod_reg16(REG_STATUS) & ST_ZONE_OK))
            zone_lost = 1;
        if (t_lost < 0 && !(hs() & HS_READY))
            t_lost = sec;
        if (t_lost >= 0 && t_back < 0 && (hs() & HS_READY))
            t_back = sec;
    }
    printf("    the air 3 C colder: the total from %.0f to %.0f mW; ready lost after %d s, back after %d s%s\n", before,
           pl.last_total_mw, t_lost, t_back, zone_lost ? " (the band was left)" : " (the band held throughout)");
    CHECK(pl.last_total_mw - before > HEATER_READY_MW);
    CHECK(t_lost >= 0 && t_lost < 60);
    CHECK(t_back > t_lost + HEATER_READY_S - HEATER_AVG_S);
    /* the band left, however briefly: gone at once */
    CHECK(hs() & HS_READY);
    pl.T[0] += 0.6;
    sim_run_ms(1500);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_ZONE_OK, 0);
    CHECK_EQ(hs() & HS_READY, 0);
    sim_run_ms(60000);
    CHECK_EQ(hs() & HS_READY, 0);                               /* and not back before its window */
    /* the cap below what the zone needs: the total sits at it; "at a limit", never "ready" */
    sim_run_ms(10 * 60 * 1000);
    CHECK(hs() & HS_READY);
    pod_wreg16(REG_HEATER_MAX_MW, 800);
    sim_run_ms(5000);
    CHECK_EQ(hs() & HS_AT_LIMIT, 0);                            /* not yet 10 s */
    sim_run_ms(8000);
    CHECK(hs() & HS_AT_LIMIT);
    sim_run_ms(10 * 60 * 1000);
    CHECK(hs() & HS_AT_LIMIT);
    CHECK_EQ(hs() & HS_READY, 0);
    pod_wreg16(REG_HEATER_MAX_MW, HEATER_MAX_MW_DEFAULT);
    /* a set point the air does not suit: where the model says a loop cannot regulate, or holds one under the floor or
     * over the limit, the bit says so */
    for (int c = 0; c < TM_NCASES; c++) {
        setup(c, 1.0, 1.0);
        sim_run_ms(45 * 60 * 1000);
        int reg = all_regulate(tm_cases[c].reg), all = reg && !floor_or_limit(tm_cases[c].p_w);
        printf("    %-26s after 45 min: %s, HEAT_STATE %04x\n", tm_cases[c].name,
               all ? "every loop regulates" : reg ? "every loop regulates, one at its floor or limit"
                                                  : "a loop cannot regulate", hs());
        if (all) {
            CHECK_EQ(hs() & HS_AT_LIMIT, 0);
            CHECK(hs() & HS_READY);
        } else {
            CHECK(hs() & HS_AT_LIMIT);
            CHECK_EQ(hs() & HS_READY, 0);
        }
    }
    /* heaters off: neither */
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT);
    sim_run_ms(15000);
    CHECK_EQ(hs() & (HS_AT_LIMIT | HS_READY), 0);
}

TESTS(heater_tests) = {
    T(t_power_up_default), T(t_setpoint), T(t_ready_to_map), T(t_closed_loop), T(t_robustness), T(t_limits),
    T(t_fuse_in), { 0, 0 }
};
