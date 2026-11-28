/* test_power.c - DroneChirp-ECP5's power: the USB-C source's advertisement from MON_CC1/MON_CC2, read by U1204 (the
 * ADS7128 at 0x10 by the connector, since 2026-11-27: each band and its edges, the higher line, the debounce, the chip
 * missing, wrong or reset, its reading rate), the power source (the drone above 6.0 V on the INA226, else USB-C; the
 * fallback to +5V_BUCK), and the heaters on USB-C alone: off below a 3.0 A advertisement, and on 3.0 A the limiter
 * that holds VBUS's current (U1309 ch1, averaged over 106 ms in the model as the INA3221 does) at or below 2.7 A:
 * its convergence, its hysteresis (no hunting, with noise and steps in the board's own load), the switch from the
 * drone, a class that drops, STATUS[13] and ALERT_N, and the new registers (POWER_SOURCE, USB_CC, HEATER_CAP_MW,
 * SOURCE_CAP_MW, CC_MV). */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "t.h"
#include "sim.h"
#include "app.h"
#include "config.h"
#include "regs.h"
#include "heater.h"
#include "monitor.h"
#include "sim_sensors.h"
#include "sensors.h"

#define CYCLE MON_PERIOD_MS
#define CC_MV_3A 1680.0                /* 330 uA x 5.1 k */
#define CC_MV_1A5 918.0                /* 180 uA x 5.1 k */
#define CC_MV_DEF 408.0                /* 80 uA x 5.1 k */
/* boot to a believed class: the TMP117s' boot check (U1204 is read only after it), U1204's identification and its
 * auto-sequence set-up, then CC_STABLE_READS readings SENS_CC_PERIOD_MS apart */
#define CC_SETTLE_MS 150

static uint16_t sr16(uint16_t off) { return pod_reg16((uint16_t)(SENS_SUB_BASE - 0x4000 + off)); }

static void usb_only(double cc_mv)
{
    env.vin_mv = 0;
    env.vbus_mv = 5000;
    env.cc_mv[0] = cc_mv;
    env.cc_mv[1] = 0;
}

static void boot_usb(double cc_mv)
{
    sim_reset();
    usb_only(cc_mv);
    app_init();
}

/* run until n more telemetry cycles have finished (each one decides the source and the limiter).  It returns at a
 * cycle's end, before the next has started: a change made then is seen by the next cycle, so a test that changes the
 * inputs after some other wait calls run_cycles(1) first (a cycle in progress may have read the chip before) */
static void run_cycles(int n)
{
    uint32_t c0 = monitor_cycles();
    for (int t = 0; t < n * (CYCLE + 250) && monitor_cycles() - c0 < (uint32_t)n; t++)
        sim_run_ms(1);
}

/* the live drone-with-USB cap the firmware should hold: (USB_I_LIMIT_MA - +5V's current) x USB_ATTACHED_V_MV, +5V's
 * current as U411 reads it (the sim's, to its 2 mA step) */
static uint16_t usb_attached_cap(void)
{
    return heater_usb_attached_cap_mw((int32_t)lround(sim_i5_ma()), 1);
}

static double heaters_mw(void)
{
    double p = 0;
    for (int k = 0; k < 4; k++)
        p += sim_heater_mw(k);
    return p;
}

static void t_cc_classes(void)
{
    /* each band, and either side of each threshold (0.2, 0.66, 1.23 V), on CC1 and on CC2 */
    static const struct { double mv; int cls; } c[] = {
        { 0, CC_NONE }, { 150, CC_NONE }, { 190, CC_NONE }, { 210, CC_DEFAULT }, { CC_MV_DEF, CC_DEFAULT },
        { 650, CC_DEFAULT }, { 670, CC_1A5 }, { CC_MV_1A5, CC_1A5 }, { 1220, CC_1A5 }, { 1240, CC_3A0 }, { CC_MV_3A, CC_3A0 },
        { 2040, CC_3A0 }, { 2600, CC_3A0 },
    };
    for (unsigned i = 0; i < sizeof c / sizeof c[0]; i++) {
        for (int line = 0; line < 2; line++) {
            sim_reset();
            env.cc_mv[line] = c[i].mv;
            app_init();
            sim_run_ms(CC_SETTLE_MS);
            uint16_t r = pod_reg16(REG_USB_CC);
            CHECK_EQ(r & 3, c[i].cls);
            CHECK_EQ(app_view()->cc_class, c[i].cls);
            CHECK_EQ((r >> 2) & 1, c[i].cls != CC_NONE && line == 1);      /* [2]: on CC2 */
            CHECK_EQ(r & ~7u, 0);
            CHECK_NEAR(pod_reg16((uint16_t)(REG_CC_MV + 2 * line)), c[i].mv, 2);
            CHECK_NEAR(pod_reg16((uint16_t)(REG_CC_MV + 2 * (1 - line))), 0, 2);
        }
    }
    /* the higher line is the one the cable uses (the other reads 0 V, or an active cable's Ra on the plug's side) */
    sim_reset();
    env.cc_mv[0] = CC_MV_DEF;
    env.cc_mv[1] = CC_MV_3A;
    app_init();
    sim_run_ms(CC_SETTLE_MS);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_3A0 | 4);
    /* the lines come from U1204, not from the pMCU's ADC: PA0/PA1 (IN0/IN1) are no longer scanned */
    CHECK_EQ(ADC_NCH, 10);
    CHECK(sim_cc_conversions > 0);
}

/* run until U1204's next reading has been handed over (sensors_cc_readings() moves) */
static void next_cc_reading(void)
{
    uint32_t n0 = sensors_cc_readings();
    for (int t = 0; t < 1100 && sensors_cc_readings() == n0; t++)
        sim_run_ms(1);
}

static void t_cc_debounce(void)
{
    /* a new class must read the same on CC_STABLE_READS (2) of U1204's readings, SENS_CC_PERIOD_MS (10 ms) apart: a
     * disturbance shorter than that (a PD message, a contact bounce) is ignored, at any phase; a real change is taken
     * within two periods and a reading (about 25 ms), as the four 5 ms ADC scans before */
    sim_reset();
    env.cc_mv[0] = CC_MV_3A;
    app_init();
    next_cc_reading();                                   /* the first, after the TMP117s' boot check */
    CHECK(sim_us < 200000);
    CHECK_EQ(app_view()->cc_class, CC_NONE);            /* one reading: not yet */
    CHECK_NEAR(pod_reg16(REG_CC_MV), CC_MV_3A, 2);
    next_cc_reading();
    CHECK_EQ(app_view()->cc_class, CC_3A0);
    int moved = 0;
    for (int ph = 0; ph < SENS_CC_PERIOD_MS; ph++) {     /* a 9 ms disturbance, starting at each phase */
        next_cc_reading();
        sim_run_ms((uint32_t)ph);
        env.cc_mv[0] = CC_MV_DEF;
        for (int t = 0; t < SENS_CC_PERIOD_MS - 1; t++) {
            sim_run_ms(1);
            moved |= app_view()->cc_class != CC_3A0;
        }
        env.cc_mv[0] = CC_MV_3A;
        for (int t = 0; t < 3 * SENS_CC_PERIOD_MS; t++) {
            sim_run_ms(1);
            moved |= app_view()->cc_class != CC_3A0;
        }
    }
    CHECK_EQ(moved, 0);
    /* a real change, at each phase: taken within two periods and a reading */
    int worst = 0;
    for (int ph = 0; ph < SENS_CC_PERIOD_MS; ph++) {
        next_cc_reading();
        sim_run_ms((uint32_t)ph);
        env.cc_mv[0] = ph & 1 ? CC_MV_DEF : CC_MV_1A5;
        int t = 0;
        while (app_view()->cc_class == CC_3A0 && t < 200) {
            sim_run_ms(1);
            t++;
        }
        CHECK_EQ(app_view()->cc_class, ph & 1 ? CC_DEFAULT : CC_1A5);
        if (t > worst)
            worst = t;
        env.cc_mv[0] = CC_MV_3A;
        sim_run_ms(4 * SENS_CC_PERIOD_MS);
        CHECK_EQ(app_view()->cc_class, CC_3A0);
    }
    printf("    a new class taken within %d ms (U1204 read every %d ms)\n", worst, SENS_CC_PERIOD_MS);
    CHECK(worst <= 2 * SENS_CC_PERIOD_MS + 6);
    env.cc_mv[0] = 0;                                    /* detached */
    sim_run_ms(26);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_NONE);
}

static void t_cc_adc(void)
{
    /* U1204 read about every SENS_CC_PERIOD_MS, one 4-byte transaction a reading; configured once */
    sim_reset();
    usb_only(CC_MV_3A);
    app_init();
    sim_run_ms(CC_SETTLE_MS);
    uint32_t n0 = sensors_cc_readings(), c0 = sim_cc_conversions, w0 = sim_cc_config_writes;
    sim_run_ms(1000);
    CHECK_NEAR(sensors_cc_readings() - n0, 1000 / SENS_CC_PERIOD_MS, 3);
    CHECK_NEAR(sim_cc_conversions - c0, 2 * (1000 / SENS_CC_PERIOD_MS), 6);
    CHECK_EQ(sim_cc_config_writes - w0, 0);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_3A0);
    CHECK_EQ(sr16(SENS_FAULTS) & SF_CC, 0);
    /* reset (BOR, back in manual mode with no channel ID): the reading after it fails, it is set up again, and the
     * class never moves (one failed reading counts as "none" once, under CC_STABLE_READS) */
    sim_cc_adc_power_cycle();
    int moved = 0;
    for (int t = 0; t < 200; t++) {
        sim_run_ms(1);
        moved |= app_view()->cc_class != CC_3A0;
    }
    CHECK_EQ(moved, 0);
    CHECK_EQ(sim_cc_config_writes - w0, 5);
    CHECK_NEAR(pod_reg16(REG_CC_MV), CC_MV_3A, 2);
    CHECK_EQ(sr16(SENS_FAULTS) & SF_CC, 0);
    /* missing: no class (so no heat on USB), CC_MV 8000h, SENS_FAULTS[3], STATUS[14] and the latch; VBUS no longer
     * checked (nothing attached, as far as the board can tell) */
    sim_run_ms(5000);
    CHECK(heaters_mw() > 1000);
    senv.nak[SIM_S_CC] = 1;
    sim_run_ms(40);                                      /* two readings missed: no class, no heat */
    CHECK_EQ(app_view()->cc_class, CC_NONE);
    CHECK_EQ(heaters_mw(), 0.0);
    CHECK_EQ(pod_reg16(REG_CC_MV), MON_NA);
    CHECK_EQ(pod_reg16(REG_CC_MV + 2), MON_NA);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_NONE);
    CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);        /* failed after three: STATUS[14] at once */
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_MON_FAULT);
    sim_run_ms(1100);                                    /* SENS_FAULTS is published once a slow cycle */
    CHECK(sr16(SENS_FAULTS) & SF_CC);
    /* failed, it is tried once a second; back, eight good readings clear it and the class returns */
    uint32_t n1 = sensors_cc_readings();
    sim_run_ms(3000);
    CHECK_NEAR(sensors_cc_readings() - n1, 3, 1);
    senv.nak[SIM_S_CC] = 0;
    sim_run_ms(10000);
    CHECK_EQ(sr16(SENS_FAULTS) & SF_CC, 0);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_3A0);
    CHECK_NEAR(pod_reg16(REG_CC_MV), CC_MV_3A, 2);
    /* something else at 0x10 (SYSTEM_STATUS bit 7 reads 0): the same */
    senv.wrong_id[SIM_S_CC] = 1;
    sim_run_ms(1200);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_NONE);
    CHECK(sr16(SENS_FAULTS) & SF_CC);
    senv.wrong_id[SIM_S_CC] = 0;
    /* missing from boot: no class ever, and the bus otherwise fine */
    sim_reset();
    usb_only(CC_MV_3A);
    senv.nak[SIM_S_CC] = 1;
    app_init();
    sim_run_ms(5000);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_NONE);
    CHECK_EQ(heaters_mw(), 0.0);
    CHECK_EQ(sr16(SENS_FAULTS), SF_CC);
    CHECK_EQ(sim_i2c2_overlaps, 0);
}

static void t_source(void)
{
    /* before the first telemetry cycle the source is not known: no heat at all */
    sim_boot();
    sim_run_ms(5);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_UNKNOWN);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), 0);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), 0);
    CHECK_EQ(sim_pwm(0) | sim_pwm(1) | sim_pwm(2) | sim_pwm(3), 0);
    /* on the drone: decided on the first cycle, the full cap */
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), HEATER_MAX_MW_LIMIT);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), HEATER_MAX_MW_LIMIT);
    sim_run_ms(3000);
    CHECK(sim_pwm(0) > 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_USB_LIMIT, 0);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_USB_LIMIT, 0);  /* no false "USB" at a drone boot */
    /* the drone gone (the LM74800 off: the INA226 reads 0): USB-only on the next cycle */
    run_cycles(1);
    usb_only(CC_MV_3A);
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    /* the threshold, 6.0 V: 5.9 V is not the drone, 6.1 V is, and coming back takes two cycles in a row */
    env.vin_mv = 5900;
    run_cycles(3);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    env.vin_mv = 6100;
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), usb_attached_cap());  /* USB is still attached */
    /* one drone reading between USB ones is not enough */
    env.vin_mv = 0;
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    env.vin_mv = 12000;
    run_cycles(1);
    env.vin_mv = 0;
    run_cycles(1);
    env.vin_mv = 12000;
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    /* both connected: the TPS2121 takes the drone's, and so does the firmware (no USB limit, but the drone-with-USB cap,
     * so losing the drone can't put more than 2.7 A on USB) */
    env.vbus_mv = 5000;
    env.cc_mv[0] = CC_MV_DEF;
    run_cycles(3);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), usb_attached_cap());
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_USB_LIMIT, 0);
    CHECK_NEAR((int16_t)pod_reg16(REG_RAILX_MA + 2 * RAILX_VBUS), 0, 1);
    /* the INA226 missing: +5V_BUCK above 4.5 V (U1310 ch2) stands for the drone ... */
    sim_reset();
    env.mon_nak[MON_U1302] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK(pod_reg16(REG_FAULTS2) & FAULT2_U1302);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    /* ... and F1301's cap, without the drone current, is the fixed estimate from +5V_BUCK's power (config.h "F1301") */
    CHECK_NEAR(pod_reg16(REG_HEATER_CAP_MW),
               heater_fuse_in_fallback_mw(heater_fuse_in_limit_ma((int16_t)lround(senv.tmpx_c[FUSE_IN_TMPX_K] * 100), 1),
                                          (int32_t)(env.v5buck_mv * sim_buck_ma() / 1000.0)), 15);
    CHECK_EQ(pod_reg16(REG_RAILX_MV + 2 * RAILX_VIN), MON_NA);
    /* ... and its absence for USB */
    run_cycles(1);
    usb_only(CC_MV_DEF);
    run_cycles(1);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    /* neither the INA226 nor U1310: no way to know, so the safe one, USB (no heat without a 3 A source) */
    sim_reset();
    env.mon_nak[MON_U1302] = env.mon_nak[MON_U1310] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), 0);
    CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);
    CHECK_EQ(sim_pwm(0) | sim_pwm(1) | sim_pwm(2) | sim_pwm(3), 0);
}

static void t_usb_without_3a(void)
{
    /* USB alone with no advertisement, default USB or 1.5 A: no heat, STATUS[13], the latch and ALERT_N */
    static const double cc[3] = { 0, CC_MV_DEF, CC_MV_1A5 };
    for (int i = 0; i < 3; i++) {
        boot_usb(cc[i]);
        sim_run_ms(5000);                               /* the zone is cold: the loops want heat */
        CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
        CHECK_EQ(pod_reg16(REG_USB_CC) & 3, i);
        CHECK_EQ(sim_pwm(0) | sim_pwm(1) | sim_pwm(2) | sim_pwm(3), 0);
        CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), 0);
        CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), 0);
        for (int k = 0; k < 4; k++)
            CHECK_EQ(pod_reg16((uint16_t)(REG_HEATER_MW + 2 * k)), 0);
        CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);
        CHECK(pod_reg16(REG_ALERT_LATCH) & ST_USB_LIMIT);
        CHECK_EQ(sim_alert_n(), 0);
        CHECK_EQ(pod_reg16(REG_STATUS) & ST_HEATER_FAULT, 0);     /* held off on purpose: no false heater fault */
        /* CONTROL[10] off: STATUS[13] still says so, but the latch (ALERT_N's place since 2026-11-27) no longer takes
         * it, and a USB limit already latched is dropped at once (the pin rose at once) */
        pod_wreg16(REG_CONTROL, CONTROL_DEFAULT & ~CTL_ALERT_USB);
        sim_run_ms(2);
        CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);
        CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_USB_LIMIT, 0);
        pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
        sim_run_ms(2);
        CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);
        CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_USB_LIMIT, 0);
        CHECK_EQ(sim_alert_n(), 1);
        /* the heaters off by the host: the USB source is not what stops them */
        pod_wreg16(REG_CONTROL, CONTROL_DEFAULT & ~CTL_HEATERS_ON);
        pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
        sim_run_ms(2);
        CHECK_EQ(pod_reg16(REG_STATUS) & ST_USB_LIMIT, 0);
        CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_USB_LIMIT, 0);
    }
}

/* the VBUS current's extremes over `ms`, and how often the cap turned round (up then down, or down then up) */
typedef struct { double i_max, i_min, cap_min, cap_max; int turns; } track_t;

static track_t track(int ms, int noise_ma)
{
    track_t r = { 0, 1e9, 1e9, 0, 0 };
    int dir = 0;
    uint16_t last = pod_reg16(REG_SOURCE_CAP_MW);
    double base = env.i5_base_ma;
    for (int t = 0; t < ms; t++) {
        if (noise_ma)
            env.i5_base_ma = base + (rand() % (2 * noise_ma + 1)) - noise_ma;
        sim_run_ms(1);
        double i = sim_vbus_ma();
        if (i > r.i_max) r.i_max = i;
        if (i < r.i_min) r.i_min = i;
        uint16_t cap = pod_reg16(REG_SOURCE_CAP_MW);
        if (cap < r.cap_min) r.cap_min = cap;
        if (cap > r.cap_max) r.cap_max = cap;
        int d = cap > last ? 1 : cap < last ? -1 : 0;
        if (d && dir && d != dir)
            r.turns++;
        if (d)
            dir = d;
        last = cap;
    }
    env.i5_base_ma = base;
    return r;
}

static void t_usb_limiter(void)
{
    /* USB alone, 3.0 A, a cold zone (the loops want all 7.2 W): from boot the cap rises from 0 and VBUS never goes
     * above 2.7 A */
    boot_usb(CC_MV_3A);
    srand(1);
    track_t r = track(30000, 0);
    printf("    from boot: VBUS at most %.1f mA (limit %d mA)\n", r.i_max, USB_I_LIMIT_MA);
    CHECK(r.i_max <= USB_I_LIMIT_MA + 5);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    CHECK_EQ(pod_reg16(REG_USB_CC), CC_3A0);
    /* converged: VBUS inside the hysteresis band, the cap where (2.7 A - 1.6 A) x 5 V puts it, the heaters at it */
    double i = sim_vbus_ma();
    CHECK(i >= USB_I_LIMIT_MA - USB_I_HYST_MA && i <= USB_I_LIMIT_MA);
    uint16_t cap = pod_reg16(REG_SOURCE_CAP_MW);
    CHECK_NEAR(cap, (USB_I_LIMIT_MA - 1600) * 5.0, 600);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), cap);
    CHECK_NEAR(heaters_mw(), cap, 30);
    CHECK(heater_demand_mw() > cap);
    CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);        /* the loops ask for more than USB gives */
    printf("    converged: VBUS %.0f mA, cap %u mW, heaters %.0f mW\n", i, cap, heaters_mw());
    /* held: over the next minute the cap does not hunt */
    r = track(60000, 0);
    CHECK(r.i_max <= USB_I_LIMIT_MA + 5);
    CHECK(r.cap_max - r.cap_min <= 50);
    CHECK(r.turns <= 1);
    /* noise on the board's own load, +-40 mA a millisecond: inside the band, nothing moves much, VBUS stays near the
     * limit, and the cap never turns round more than a few times */
    r = track(60000, 40);
    CHECK(r.i_max <= USB_I_LIMIT_MA + 45);
    CHECK(r.cap_max - r.cap_min <= 400);
    CHECK(r.turns <= 6);
    printf("    noise +-40 mA: VBUS %.0f-%.0f mA, cap %.0f-%.0f mW, %d turns\n", r.i_min, r.i_max, r.cap_min, r.cap_max,
           r.turns);
    /* a step in the board's load (+300 mA: the FPGA's SerDes on, to 2.95 A, still under the source's 3.0 A): VBUS is
     * back under 2.7 A within two telemetry cycles (a step just before a reading is mostly outside its 106 ms average,
     * so the first may miss it), and the cap does not oscillate after */
    env.i5_base_ma += 300;
    int t_back = -1;
    for (int t = 0; t < 2000; t++) {
        sim_run_ms(1);
        if (t_back < 0 && sim_vbus_ma() <= USB_I_LIMIT_MA)
            t_back = t;
    }
    CHECK(t_back >= 0 && t_back <= 2 * CYCLE);
    printf("    +300 mA step: VBUS back under %d mA after %d ms\n", USB_I_LIMIT_MA, t_back);
    r = track(30000, 0);
    CHECK(r.i_max <= USB_I_LIMIT_MA + 5);
    CHECK(r.turns <= 1);
    CHECK_NEAR(pod_reg16(REG_SOURCE_CAP_MW), (USB_I_LIMIT_MA - 1900) * 5.0, 600);
    /* and the load back down (-300 mA): the cap rises again, slowly (about 1 s), to the band */
    env.i5_base_ma -= 300;
    run_cycles(1);
    uint16_t c0 = pod_reg16(REG_SOURCE_CAP_MW);
    run_cycles(1);
    uint16_t c1 = pod_reg16(REG_SOURCE_CAP_MW);
    CHECK(c1 > c0);
    CHECK(c1 - c0 < 1500 * 0.5);                        /* a fraction of the 1.5 W of headroom per cycle, not a jump */
    r = track(20000, 0);
    CHECK(r.i_max <= USB_I_LIMIT_MA + 5);
    i = sim_vbus_ma();
    CHECK(i >= USB_I_LIMIT_MA - USB_I_HYST_MA - 20 && i <= USB_I_LIMIT_MA);
    /* the host's own HEATER_MAX_MW below the USB cap: the host limits, not USB */
    pod_wreg16(REG_HEATER_MAX_MW, 2000);
    sim_run_ms(CYCLE + 10);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), 2000);
    CHECK(pod_reg16(REG_SOURCE_CAP_MW) > 2000);
    CHECK_NEAR(heaters_mw(), 2000, 30);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_USB_LIMIT, 0);
}

static void t_drone_to_usb(void)
{
    /* on the drone with USB also attached (the bench), heaters at the drone-with-USB cap, the drone input goes away: USB
     * takes +5V and +5V_HEAT (both TPS2121s) at once.  The live cap (config.h USB_ATTACHED_*) keeps that step at or
     * under 2.7 A (the fixed 7 W of before put 3.0 A on it at 1.6 A of board, 3.46 A at 1.94 A), and the USB limiter
     * then takes over.  (Drone alone, the board just loses power when the drone goes.) */
    sim_boot();
    env.vbus_mv = 5000;
    env.cc_mv[0] = CC_MV_3A;
    env.cc_mv[1] = 0;
    sim_run_ms(20000);
    uint16_t cap = usb_attached_cap();
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), cap);
    CHECK_NEAR(heaters_mw(), cap, 50);
    usb_only(CC_MV_3A);
    double peak = 0;
    int t_back = -1;
    for (int t = 0; t < 3000; t++) {
        sim_run_ms(1);
        double i = sim_vbus_ma();
        if (i > peak)
            peak = i;
        if (t_back < 0 && i <= USB_I_LIMIT_MA)
            t_back = t;
    }
    CHECK(t_back == 0);                                  /* never over */
    CHECK(peak <= USB_I_LIMIT_MA);
    printf("    drone -> USB at %.2f W: VBUS %.0f mA at first (limit %d mA)\n", cap / 1000.0, peak, USB_I_LIMIT_MA);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_USB);
    track_t r = track(30000, 0);
    printf("    then: VBUS at most %.1f mA while the USB cap rises from 0\n", r.i_max);
    CHECK(r.i_max <= USB_I_LIMIT_MA + 5);
    double i = sim_vbus_ma();
    CHECK(i >= USB_I_LIMIT_MA - USB_I_HYST_MA - 20 && i <= USB_I_LIMIT_MA);
    /* and back on the drone (USB still attached): the drone-with-USB cap after two cycles, the heaters ramp to it */
    run_cycles(1);
    env.vin_mv = 12000;
    run_cycles(2);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), SRC_DRONE);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), usb_attached_cap());
    sim_run_ms(30000);
    CHECK_NEAR(heaters_mw(), usb_attached_cap(), 50);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_USB_LIMIT, 0);
}

/* the drone-with-USB cap is live (config.h USB_ATTACHED_*): it follows +5V's measured current, and at each board load
 * the drone-loss step stays at or under 2.7 A: POWER_BUDGET's 1.94 A typical, 2.2 A, the old 1.6 A, a board over 2.7 A
 * (no heat at all), and U411 silent (the maximum assumed: no heat) */
static void t_usb_attached_live(void)
{
    CHECK_EQ(heater_usb_attached_cap_mw(1600, 1), 5060);
    CHECK_EQ(heater_usb_attached_cap_mw(1940, 1), 3496);
    CHECK_EQ(heater_usb_attached_cap_mw(2800, 1), 0);
    CHECK_EQ(heater_usb_attached_cap_mw(-50, 1), HEATER_MAX_MW_LIMIT);     /* (a noisy negative reading: the 9 W cap) */
    CHECK_EQ(heater_usb_attached_cap_mw(1000, 0), 0);                      /* not measured: POWER_BUDGET's maximum */
    static const double i5[] = { 1940, 2200, 1600, 2400 };
    for (unsigned n = 0; n < sizeof i5 / sizeof i5[0]; n++) {
        sim_boot();
        env.i5_base_ma = i5[n];
        env.vbus_mv = 5000;
        env.cc_mv[0] = CC_MV_3A;
        sim_run_ms(40000);                              /* cold zone: the loops sit on the cap */
        uint16_t cap = usb_attached_cap();
        CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), cap);
        CHECK_NEAR(heaters_mw(), cap, 50);
        usb_only(CC_MV_3A);
        double peak = 0;
        for (int t = 0; t < 1000; t++) {
            sim_run_ms(1);
            if (sim_vbus_ma() > peak)
                peak = sim_vbus_ma();
        }
        printf("    +5V at %.2f A: cap %.2f W, VBUS %.0f mA at the drone's loss\n", i5[n] / 1000.0, cap / 1000.0, peak);
        CHECK(peak <= USB_I_LIMIT_MA);
    }
    /* the board's load moves on the drone: the cap follows on the next telemetry cycle */
    sim_boot();
    env.vbus_mv = 5000;
    env.cc_mv[0] = CC_MV_3A;
    sim_run_ms(20000);
    env.i5_base_ma = 2300;
    run_cycles(2);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), usb_attached_cap());
    CHECK(heaters_mw() <= usb_attached_cap() + 5);
    env.i5_base_ma = 2750;                              /* over 2.7 A alone: no heat */
    run_cycles(2);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), 0);
    CHECK_EQ(heaters_mw(), 0.0);
    /* U411 silent: no measured +5V current, so the maximum's, and no heat */
    env.i5_base_ma = 1600;
    env.mon_nak[MON_U411] = 1;
    sim_run_ms(5000);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), 0);
    CHECK_EQ(heaters_mw(), 0.0);
    /* USB unplugged: the drone alone, F1301's cap only (12 V: the 9 W cap) */
    env.mon_nak[MON_U411] = 0;
    env.vbus_mv = 0;
    env.cc_mv[0] = 0;
    sim_run_ms(5000);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), HEATER_MAX_MW_LIMIT);
}

static void t_class_drops(void)
{
    /* on USB at 3.0 A with the heaters running, the source drops its advertisement to 1.5 A: the heaters are off
     * within the debounce and one scan, well inside the Type-C sink's 60 ms (tSinkAdj) */
    boot_usb(CC_MV_3A);
    sim_run_ms(20000);
    CHECK(heaters_mw() > 3000);
    env.cc_mv[0] = CC_MV_1A5;
    int t_off = -1;
    for (int t = 0; t < 200 && t_off < 0; t++) {
        sim_run_ms(1);
        if (heaters_mw() == 0.0)
            t_off = t;
    }
    CHECK(t_off >= 0 && t_off <= 30);
    printf("    3.0 A -> 1.5 A: the heaters off after %d ms\n", t_off);
    sim_run_ms(2000);
    CHECK_EQ(heaters_mw(), 0.0);
    CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);
    /* back to 3.0 A: the cap starts again from nothing and rises */
    env.cc_mv[0] = CC_MV_3A;
    sim_run_ms(30000);
    CHECK(heaters_mw() > 3000);
    CHECK(sim_vbus_ma() <= USB_I_LIMIT_MA);
    /* the cable pulled and replaced by a default-USB port: off at once */
    env.cc_mv[0] = CC_MV_DEF;
    sim_run_ms(30);
    CHECK_EQ(heaters_mw(), 0.0);
}

static void t_vbus_unseen(void)
{
    /* U1309 (VBUS's monitor) missing on USB at 3.0 A: the current cannot be held, so no heat; its fault reported */
    sim_reset();
    usb_only(CC_MV_3A);
    env.mon_nak[MON_U1309] = 1;
    app_init();
    sim_run_ms(5000);
    CHECK(pod_reg16(REG_FAULTS2) & FAULT2_U1309);
    CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);
    CHECK_EQ(pod_reg16(REG_SOURCE_CAP_MW), 0);
    CHECK_EQ(heaters_mw(), 0.0);
    CHECK(pod_reg16(REG_STATUS) & ST_USB_LIMIT);
    /* it comes back: eight good cycles, then the limiter runs */
    env.mon_nak[MON_U1309] = 0;
    sim_run_ms(20000);
    CHECK_EQ(pod_reg16(REG_FAULTS2) & FAULT2_U1309, 0);
    CHECK(heaters_mw() > 2000);
    CHECK(sim_vbus_ma() <= USB_I_LIMIT_MA);
}

TESTS(power_tests) = {
    T(t_cc_classes), T(t_cc_debounce), T(t_cc_adc), T(t_source), T(t_usb_without_3a), T(t_usb_limiter), T(t_drone_to_usb),
    T(t_usb_attached_live), T(t_class_drops), T(t_vbus_unseen), { 0, 0 },
};
