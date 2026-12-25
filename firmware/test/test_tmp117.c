/* test_tmp117.c - the boot-time EEPROM check of the four TMP117s (data sheet 7.5.1.2, Figure 7-7) against a model
 * of the sensor with its EEPROM, and THERM_N: the hardware heater cut-off it gives, with and without the pMCU. */
#include "t.h"
#include "sim.h"
#include "app.h"
#include "regs.h"
#include "tmp117.h"

#define WANT_CFG   TMP117_CONFIG
#define WANT_THIGH 0x2A80           /* 85.00 C = 10880 x 7.8125 mC */
#define WANT_TLOW  0x2800           /* 80.00 C */

static void fresh_board(void)
{
    sim_reset();
    for (int k = 0; k < 4; k++)
        sim_tmp117_eeprom(k, TMP117_FACTORY_CONFIG, TMP117_FACTORY_THIGH, TMP117_FACTORY_TLOW);
}

static void check_cells(int k)
{
    CHECK_EQ(tmp117m[k].ee[0], WANT_CFG);
    CHECK_EQ(tmp117m[k].ee[1], WANT_THIGH);
    CHECK_EQ(tmp117m[k].ee[2], WANT_TLOW);
    CHECK_EQ(tmp117m[k].eun, 0);                    /* locked again by the general-call reset */
    CHECK_EQ(tmp117m[k].writes_while_busy, 0);
    CHECK_EQ(tmp117m[k].writes_during_por, 0);
    CHECK_EQ(tmp117m[k].cfg & 0x0FFC, WANT_CFG);    /* and the registers carry them */
}

static void t_constants(void)
{
    CHECK_EQ(tmp117_ee_want(0), 0x0130);            /* CC, CONV 010, AVG 01, T/nA 1, POL 0, DR/Alert 0 */
    CHECK_EQ(tmp117_ee_want(1), WANT_THIGH);
    CHECK_EQ(tmp117_ee_want(2), WANT_TLOW);
    CHECK_EQ(tmp117_raw_to_c100((int16_t)WANT_THIGH), 8500);
    CHECK_EQ(tmp117_raw_to_c100((int16_t)WANT_TLOW), 8000);
}

static void t_fresh_sensors_programmed(void)
{
    fresh_board();
    app_init();
    sim_run_ms(300);
    CHECK(tmp117_ee_done());
    for (int k = 0; k < 4; k++) {
        CHECK_EQ(tmp117_ee_result(k), TMP117_EE_PROGRAMMED);
        CHECK_EQ(tmp117_ee_found(k, 0), TMP117_FACTORY_CONFIG);
        CHECK_EQ(tmp117m[k].ee_writes, 3);
        check_cells(k);
        CHECK_EQ(tmp117m[k].resets, 2);             /* one to read the cells, one to lock and reload */
    }
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM), 0x2222);
    sim_run_ms(600);                                /* and the normal readings follow */
    for (int k = 0; k < 4; k++)
        CHECK(tmp117_valid(k));
    /* the next boot finds them right and writes nothing */
    sim_tmp117_power_cycle();
    app_init();
    sim_run_ms(300);
    for (int k = 0; k < 4; k++) {
        CHECK_EQ(tmp117_ee_result(k), TMP117_EE_OK);
        CHECK_EQ(tmp117m[k].ee_writes, 3);
    }
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM), 0x1111);
}

static void t_partial_and_slow(void)
{
    /* sensor 2's THigh only is wrong, and its EEPROM is slow (25 ms a location): one cell written, after polling */
    sim_reset();
    env.tmp117_prog_us = 25000;
    sim_tmp117_eeprom(2, WANT_CFG, TMP117_FACTORY_THIGH, WANT_TLOW);
    app_init();
    sim_run_ms(300);
    CHECK_EQ(tmp117m[0].ee_writes + tmp117m[1].ee_writes + tmp117m[3].ee_writes, 0);
    CHECK_EQ(tmp117m[2].ee_writes, 1);
    check_cells(2);
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM), 0x1211);
    /* a sensor in alert mode with POL = 1 (ALERT active high) is put right too */
    sim_reset();
    sim_tmp117_eeprom(1, (WANT_CFG & ~0x0010) | 0x0008, WANT_THIGH, WANT_TLOW);
    app_init();
    sim_run_ms(300);
    CHECK_EQ(tmp117m[1].ee_writes, 1);
    check_cells(1);
}

static void t_absent_and_stuck(void)
{
    fresh_board();
    env.tmp117_nak[1] = 1;
    tmp117m[3].ee_stuck = 1;                        /* its cells will not take */
    app_init();
    sim_run_ms(400);
    CHECK_EQ(tmp117_ee_result(0), TMP117_EE_PROGRAMMED);
    CHECK_EQ(tmp117_ee_result(1), TMP117_EE_ABSENT);
    CHECK_EQ(tmp117_ee_result(2), TMP117_EE_PROGRAMMED);
    CHECK_EQ(tmp117_ee_result(3), TMP117_EE_FAILED);
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM), 0x3242);
    CHECK_EQ(tmp117m[3].eun, 0);                    /* still locked afterwards */
    sim_run_ms(1500);
    CHECK(tmp117_valid(0) && tmp117_valid(2));
    CHECK(tmp117_failed(1));
    sim_run_ms(6000);                               /* 3 has the factory's limits: trusted when its registers are right */
    CHECK_EQ(tmp117m[3].thigh, WANT_THIGH);
    CHECK(tmp117_valid(3));
}

/* A sensor that answers and has stopped measuring: caught within 5 s, its configuration written again, trusted again
 * once the flag was seen and after TMP117_RECOVER_COUNT good reads; one that stays stopped stays failed.  Conversions up to 1.8 times as long as
 * printed never raise a false alarm, at 40 phases each. */
static void t_stopped(void)
{
    for (int k = 0; k < 4; k++) {
        sim_reset();
        app_init();
        sim_run_ms(3000);
        CHECK(tmp117_valid(k));
        tmp117m[k].frozen = 1;
        int seen = -1;
        for (int ms = 0; ms < 5000 && seen < 0; ms += 10) {
            sim_run_ms(10);
            if (tmp117_failed(k))
                seen = ms;
        }
        CHECK(seen >= 0);
        for (int j = 0; j < 4; j++)
            CHECK(j == k || tmp117_valid(j));
        sim_run_ms(6500);                           /* round the 12 looks, 3 s; its flag, 0.75 s; 8 good reads, 2 s */
        CHECK(tmp117_valid(k));                     /* the write woke it */
        CHECK_EQ(tmp117m[k].frozen, 0);
        tmp117m[k].frozen = 2;
        sim_run_ms(5000);
        CHECK(tmp117_failed(k));
        int bad = 0;                                /* it answers with a good number all the while */
        for (int i = 0; i < 300; i++) {
            sim_run_ms(100);
            bad += !tmp117_failed(k);
        }
        CHECK_EQ(bad, 0);
    }
    for (int i = 0; i < 40; i++) {
        sim_reset();
        env.tmp117_slow = 0.9 + 0.9 * i / 39;
        app_init();
        int alarms = 0;
        for (int n = 0; n < 3000; n++) {
            sim_run_ms(10);
            for (int k = 0; k < 4; k++)
                alarms += tmp117_failed(k);
        }
        CHECK_EQ(alarms, 0);
    }
}

/* A sensor whose cells did not take and that restarts by itself comes back with a limit of 192 C, in alert mode: the
 * three registers are right again within 5 s (12 looks of 250 ms, one more for each of the three: a wrong value is read twice
 * before it is acted on), and the sensor counts as failed meanwhile. */
static void t_restarted_wrong(void)
{
    fresh_board();
    tmp117m[2].ee_stuck = 1;
    app_init();
    sim_run_ms(6000);
    CHECK(tmp117_valid(2));
    CHECK_EQ(tmp117m[2].thigh, WANT_THIGH);         /* the registers were put right, though the cells were not */
    CHECK_EQ(tmp117m[2].tlow, WANT_TLOW);
    CHECK_EQ(tmp117m[2].cfg & 0x0FFC, WANT_CFG);
    sim_tmp117_eeprom(2, TMP117_FACTORY_CONFIG, TMP117_FACTORY_THIGH, TMP117_FACTORY_TLOW);     /* loads them */
    int failed = 0;
    for (int ms = 0; ms < 5000; ms += 10) {
        sim_run_ms(10);
        failed |= tmp117_failed(2);
    }
    CHECK(failed);
    CHECK_EQ(tmp117m[2].thigh, WANT_THIGH);
    CHECK_EQ(tmp117m[2].tlow, WANT_TLOW);
    CHECK_EQ(tmp117m[2].cfg & 0x0FFC, WANT_CFG);
    CHECK_EQ(tmp117m[2].eun, 0);
    env.temp_c[2] = 90;
    sim_run_ms(50);
    CHECK_EQ(hw_therm_n(), 0);                      /* and the cut-off is back */
    env.temp_c[2] = 40;
    sim_run_ms(6000);
    CHECK(tmp117_valid(2));
}

static void t_one_bad_read(void)
{
    /* one register read back wrong, once: the sensor and its heater go on; the same bit wrong for good is acted on */
    static const uint16_t bit[4] = { 0, 0x0400, 0x0100, 0x0020 };
    sim_boot();
    sim_run_ms(3000);
    for (int ri = 1; ri < 4; ri++) {
        tmp117m[1].flip_once[ri] = bit[ri];
        int failed = 0;
        for (int ms = 0; ms < 4000; ms += 10) {
            sim_run_ms(10);
            failed |= tmp117_failed(1);
        }
        CHECK_EQ(tmp117m[1].flip_once[ri], 0);      /* it was read */
        CHECK(!failed);
    }
    tmp117m[1].tlow ^= 0x0020;
    int failed = 0;
    for (int ms = 0; ms < 4000; ms += 10) {
        sim_run_ms(10);
        failed |= tmp117_failed(1);
    }
    CHECK(failed);
    CHECK_EQ(tmp117m[1].tlow, WANT_TLOW);
}

static void t_therm_n(void)
{
    sim_boot();
    for (int k = 0; k < 4; k++)
        env.temp_c[k] = 60.0;
    sim_run_ms(30);
    pod_wreg16(REG_CONTROL, CTL_HEATERS_ON | CTL_REFCLK_AUTO);     /* both ALERT masks off */
    sim_run_ms(3000);
    CHECK_EQ(sim_therm_n(), 1);
    CHECK(sim_pwm(0) > 0 && sim_heater_mw(0) > 0);
    CHECK_EQ(sim_alert_n(), 1);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_THERM, 0);
    env.temp_c[2] = 85.5;                           /* above THigh: the sensor pulls THERM_N */
    sim_run_ms(2);
    CHECK_EQ(sim_therm_n(), 0);
    CHECK_EQ(sim_heater_mw(0) + sim_heater_mw(1) + sim_heater_mw(2) + sim_heater_mw(3), 0);   /* cut in hardware */
    CHECK(pod_reg16(REG_STATUS) & ST_THERM);
    CHECK_EQ(sim_alert_n(), 0);              /* not maskable */
    sim_run_ms(5000);
    CHECK_EQ(sim_pwm(0) | sim_pwm(1) | sim_pwm(2) | sim_pwm(3), 0);   /* the loops are held off as well */
    CHECK_EQ(pod_reg16(REG_FAULTS) & 0x70, 0);      /* and no false heater fault from the missing current */
    env.temp_c[2] = 82.0;                           /* between TLow and THigh: therm mode holds */
    sim_run_ms(20000);
    CHECK_EQ(sim_therm_n(), 0);
    env.temp_c[2] = 79.0;
    sim_run_ms(15000);
    CHECK_EQ(sim_therm_n(), 1);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_THERM, 0);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_THERM);   /* latched for the host */
    CHECK_EQ(sim_alert_n(), 0);
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    sim_run_ms(2);
    CHECK_EQ(sim_alert_n(), 1);
    CHECK(sim_pwm(0) > 0 || sim_pwm(1) > 0 || sim_pwm(2) > 0);   /* regulating again */
}

static void t_cutoff_without_the_pmcu(void)
{
    /* programmed sensors protect the pod with the pMCU stuck (crashed with the heaters full on, or in the
     * bootloader): the sensors power up from EEPROM in therm mode, and THERM_N gates the PWMs */
    sim_reset();
    sim_tmp117_power_cycle();
    for (int k = 0; k < 4; k++)                 /* all four groups, HEAT4_SET (PA11) through U509 included */
        hw_heater_pwm(k, HEATER_PWM_TOP);
    sim_advance_us(5000);                           /* no app_poll(): nothing on the pMCU runs */
#ifdef HEAT_ARM_PIN
    /* rp14: in reset, blank or in the ROM bootloader (which drives HEAT2_SET high and pulls HEAT3_SET up) HEAT_ARM is
     * low, THERM_N with it, and no group heats whatever its set line does */
    CHECK_EQ(sim_therm_n(), 0);
    for (int k = 0; k < 4; k++)
        CHECK_EQ(sim_heater_mw(k), 0.0);
    hw_pin_write(PIN_HEAT_ARM, 1);                  /* crashed after arming, the pin still driven: the sensors' turn */
    sim_advance_us(1000);
#endif
    CHECK(sim_heater_mw(0) > 1900.0);
    CHECK(sim_heater_mw(3) > 1900.0);
    env.temp_c[0] = 90.0;
    sim_advance_us(1000);
    CHECK_EQ(sim_therm_n(), 0);
    CHECK_EQ(sim_heater_mw(0), 0.0);
    CHECK_EQ(sim_heater_mw(3), 0.0);
    env.temp_c[0] = 79.0;
    sim_advance_us(1000);
    CHECK_EQ(sim_therm_n(), 1);
    /* the same with factory sensors (alert mode, THigh 192 C): no protection, which is why the firmware programs
     * the EEPROM */
    sim_reset();
    for (int k = 0; k < 4; k++)
        sim_tmp117_eeprom(k, TMP117_FACTORY_CONFIG, TMP117_FACTORY_THIGH, TMP117_FACTORY_TLOW);
    for (int k = 0; k < 4; k++)                 /* all four groups, HEAT4_SET (PA11) through U509 included */
        hw_heater_pwm(k, HEATER_PWM_TOP);
    env.temp_c[0] = 90.0;
    sim_advance_us(1000);
#ifdef HEAT_ARM_PIN
    CHECK_EQ(sim_heater_mw(0), 0.0);                /* rp14: not armed, so even these cannot overheat the board */
    hw_pin_write(PIN_HEAT_ARM, 1);                  /* (the firmware never arms with limits like these: test_boot.c) */
    sim_advance_us(1000);
#endif
    CHECK_EQ(sim_therm_n(), 1);
    CHECK(sim_heater_mw(0) > 1900.0);
}

TESTS(tmp117_tests) = {
    T(t_constants), T(t_fresh_sensors_programmed), T(t_partial_and_slow), T(t_absent_and_stuck), T(t_stopped), T(t_restarted_wrong), T(t_one_bad_read), T(t_therm_n),
    T(t_cutoff_without_the_pmcu), { 0, 0 },
};
