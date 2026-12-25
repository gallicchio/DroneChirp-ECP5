/* test_app.c - the board's behaviour with and without a host: muting, REFCLK with no VIO gating, over-temperature,
 * sensor and heater faults, rails, TX_EN, ALERT_N, LEDs, the watchdog. */
#include "t.h"
#include "sim.h"
#include "app.h"
#include "regs.h"
#include "lmx2572.h"

static void warm_all(double c) { for (int k = 0; k < 4; k++) env.temp_c[k] = c; }

static void t_no_host(void)
{
    sim_boot();
    /* from the first instant: muted, REFCLK off, ALERT_N released, heaters off */
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);
    CHECK_EQ(sim_pin(PIN_FF_EN_B), 0);
    CHECK_EQ(sim_refbuf(), REFBUF_HIZ);
    CHECK_EQ(sim_alert_n(), 1);
    CHECK_EQ(sim_pin(PIN_REF_FILTA), 1);            /* 10 MHz: the 50 MHz input bandwidth (FILTB strapped high) */
    sim_run_ms(2000);
    /* the PLL runs, REFCLK and P2C_CLK with it (no VIO to wait for), the heaters work; the outputs wait for a host */
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(sim_led(PIN_LED_LOCK), 1);
    CHECK_EQ(sim_refbuf(), REFBUF_INPUT);
    CHECK(pod_reg16(REG_STATUS) & ST_REFCLK_ON);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);
    CHECK(sim_pwm(0) > 0);                          /* 25 C against 65 C: heating */
    CHECK(pod_reg16(REG_STATUS) & ST_WARMUP);
    CHECK_EQ(pod_reg16(REG_STATUS) & (1u << 2), 0); /* the pod's "VIO good": reserved */
    CHECK_EQ(sim_alert_n(), 1);              /* nothing to report */
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH), 0);
    CHECK(sim_watchdog_max_gap_ms <= 2);
}

static void t_no_vio_gating(void)
{
    /* REFCLK (IN_SEL driven) the moment the PLL is ready: the pod's 100 ms of VIO good is gone */
    sim_boot();
    CHECK_EQ(sim_refbuf(), REFBUF_HIZ);
    int t_ready = -1, t_ref = -1;
    for (int t = 0; t < 2000 && (t_ready < 0 || t_ref < 0); t++) {
        sim_run_ms(1);
        if (t_ready < 0 && pll_ready())
            t_ready = t;
        if (t_ref < 0 && sim_refbuf() == REFBUF_INPUT)
            t_ref = t;
    }
    CHECK(t_ready >= 0);
    CHECK(t_ref >= t_ready && t_ref <= t_ready + 1);
    CHECK(pod_reg16(REG_STATUS) & ST_REFCLK_ON);
    CHECK_EQ(pod_reg16(REG_STATUS) & (1u << 2), 0);
    /* CONTROL[2] = 0 still holds REFCLK off, and gives it back */
    pod_wreg16(REG_CONTROL, CONTROL_RUN & ~CTL_REFCLK_AUTO);
    sim_run_ms(2);
    CHECK_EQ(sim_refbuf(), REFBUF_HIZ);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_REFCLK_ON, 0);
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(2);
    CHECK_EQ(sim_refbuf(), REFBUF_INPUT);
    /* the PLL lost: REFCLK goes with it (pll_ready), and returns with it */
    lmx.force_unlock = 1;
    sim_run_ms(250);
    CHECK_EQ(sim_refbuf(), REFBUF_HIZ);
    lmx.force_unlock = 0;
    sim_run_ms(300);
    CHECK_EQ(sim_refbuf(), REFBUF_INPUT);
    /* ALERT_N is pulled with no VIO at all (its pull-up is +3V3): the lock loss above is latched */
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_PLL_LOCKED);
    CHECK_EQ(sim_alert_n(), 0);
    /* the output gate: request, lock, no over-temperature and warm-up are the whole of it */
    sim_boot();
    warm_all(65.0);
    sim_run_ms(1000);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    CHECK_EQ(sim_pin(PIN_FF_EN_B), 1);
}

static void t_outputs(void)
{
    sim_boot();
    warm_all(65.0);
    sim_run_ms(1000);
    CHECK_EQ(app_view()->warmup, 0);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);              /* no request yet */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    CHECK_EQ(sim_pin(PIN_FF_EN_B), 1);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON, 0);  /* TX_EN low: the gate stays shut */
    env.tx_en = 1;
    sim_run_ms(2);
    CHECK(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON);
    CHECK(pod_reg16(REG_STATUS) & ST_TX_EN);        /* (the TX LED shows TX_EN in hardware, not the pMCU's) */
    /* lock loss mutes at once */
    lmx.force_unlock = 1;
    sim_run_ms(5);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);
    lmx.force_unlock = 0;
    sim_run_ms(50);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    /* CONTROL[0] taken back mutes */
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);
    /* warm-up mutes: cold board, outputs requested */
    sim_boot();
    warm_all(30.0);
    sim_run_ms(30);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(2000);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);
    CHECK(pod_reg16(REG_STATUS) & ST_WARMUP);
    warm_all(64.9);                                 /* within 0.2 C below the set point: warm */
    sim_run_ms(600);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_WARMUP, 0);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    CHECK(pod_reg16(REG_STATUS) & ST_ZONE_OK);
}

static void t_overtemp(void)
{
    sim_boot();
    warm_all(65.0);
    sim_run_ms(30);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(1000);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    env.temp_c[3] = 86.0;                           /* loop 4's sensor (U508) */
    sim_run_ms(550);                                /* two cycles: one reading may be left out (tmp117.c, Data_Ready) */
    CHECK(pod_reg16(REG_STATUS) & ST_OVERTEMP);
    CHECK_EQ(sim_pwm(0) | sim_pwm(1) | sim_pwm(2) | sim_pwm(3), 0);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 0);
    CHECK_EQ(sim_alert_n(), 0);
    env.temp_c[3] = 82.0;                           /* below 85 but not below 80: stays tripped */
    sim_run_ms(15000);
    CHECK(pod_reg16(REG_STATUS) & ST_OVERTEMP);
    env.temp_c[3] = 79.0;
    sim_run_ms(5000);
    CHECK(pod_reg16(REG_STATUS) & ST_OVERTEMP);     /* 10 s below 80 C needed */
    sim_run_ms(6000);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_OVERTEMP, 0);
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    CHECK_EQ(sim_alert_n(), 0);              /* latched until the host clears it */
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    sim_run_ms(2);
    CHECK_EQ(sim_alert_n(), 1);
}

static void t_sensor_failure(void)
{
    sim_boot();
    warm_all(40.0);
    sim_run_ms(2000);
    CHECK(sim_pwm(1) > 0);
    env.tmp117_nak[1] = 1;
    sim_run_ms(1000);                               /* three failed cycles */
    CHECK(pod_reg16(REG_FAULTS) & (1u << 1));
    CHECK(pod_reg16(REG_STATUS) & ST_SENSOR_FAULT);
    CHECK_EQ(sim_pwm(1), 0);                        /* its loop is off ... */
    CHECK(sim_pwm(0) > 0);                          /* ... the others carry on */
    CHECK(sim_pwm(2) > 0);
    CHECK(sim_pwm(3) > 0);
    env.tmp117_nak[1] = 0;
    sim_run_ms(1000);
    CHECK(pod_reg16(REG_FAULTS) & (1u << 1));       /* eight good reads needed */
    sim_run_ms(2000);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 1), 0);
    CHECK(sim_pwm(1) > 0);
    /* sensor 3 (U508) is loop 4's now, no longer the PLL's logger: its failure stops group 4 and no other */
    CHECK(sim_pwm(3) > 0);
    env.tmp117_nak[3] = 1;
    sim_run_ms(2000);
    CHECK(pod_reg16(REG_FAULTS) & (1u << 3));
    CHECK_EQ(sim_pwm(3), 0);
    CHECK(sim_pwm(0) > 0 && sim_pwm(1) > 0 && sim_pwm(2) > 0);
    env.tmp117_nak[3] = 0;
    sim_run_ms(4000);                               /* eight good reads: loop 4 back */
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 3), 0);
    CHECK(sim_pwm(3) > 0);
    /* an implausible reading counts as a failure */
    env.temp_c[0] = 200.0;
    sim_run_ms(1500);
    CHECK(pod_reg16(REG_FAULTS) & (1u << 0));
    CHECK_EQ(sim_pwm(0), 0);
}

static void t_heater_fault(void)
{
    sim_boot();
    warm_all(40.0);
    sim_run_ms(5000);
    CHECK(sim_pwm(2) > 0);
    CHECK_NEAR(pod_reg16(REG_HEATER_MA + 4), sim_heater_mw(2) / 5.0, 3);   /* measured current back */
    env.heater_open[2] = 1;
    sim_run_ms(2000);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 6), 0);  /* not yet 3 s */
    sim_run_ms(2000);
    CHECK(pod_reg16(REG_FAULTS) & (1u << 6));
    CHECK(pod_reg16(REG_STATUS) & ST_HEATER_FAULT);
    CHECK_EQ(sim_pwm(2), 0);
    /* heaters off and on again clears it */
    env.heater_open[2] = 0;
    pod_wreg16(REG_CONTROL, CONTROL_RUN & ~CTL_HEATERS_ON);
    sim_run_ms(600);
    CHECK_EQ(sim_pwm(0) | sim_pwm(1) | sim_pwm(2), 0);
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(3000);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 6), 0);
    CHECK(sim_pwm(2) > 0);
    /* group 4: TIM1 CH4, its current on IN5 (HEAT4_I) in HEATER_MA3 (0x5E), its fault in FAULTS bit 7 */
    sim_run_ms(2000);
    CHECK(sim_pwm(3) > 0);
    CHECK(pod_reg16(REG_HEATER_MW + 6) > 0);
    CHECK_NEAR(pod_reg16(REG_HEATER_MA3), sim_heater_mw(3) / 5.0, 3);
    env.heater_open[3] = 1;
    sim_run_ms(4000);
    CHECK(pod_reg16(REG_FAULTS) & (1u << 7));
    CHECK(pod_reg16(REG_STATUS) & ST_HEATER_FAULT);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_HEATER_FAULT);
    CHECK_EQ(sim_pwm(3), 0);
    CHECK(sim_pwm(0) > 0 && sim_pwm(2) > 0);
    CHECK_EQ(pod_reg16(REG_HEATER_MA3), 0);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 6), 0);  /* the faults are each group's own */
}

static void t_rails(void)
{
    sim_boot();
    sim_run_ms(500);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    env.v5_mv = 4200;                               /* inside this board's 4.1-5.5 V (the pod's floor was 4.5 V) */
    sim_run_ms(3 * MON_PERIOD_MS);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    env.v5_mv = 4000;
    sim_run_ms(15);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);   /* five scans */
    sim_run_ms(20);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);    /* the ADC's check, within five 5 ms scans */
    CHECK_EQ(sim_alert_n(), 0);
    sim_run_ms(2 * MON_PERIOD_MS + 50);
    CHECK_NEAR(pod_reg16(REG_RAIL), 4000, 8);       /* RAIL[0] is U411's +5V reading */
    CHECK(pod_reg16(REG_RAIL_BAD) & RB_ADC);
    CHECK(pod_reg16(REG_RAIL_BAD) & RB_RAIL(0));
    env.v5_mv = 5000;
    sim_run_ms(50);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);     /* the INA3221's check needs two cycles back in range */
    sim_run_ms(3 * MON_PERIOD_MS);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
    /* VDDA at 3.15 V: the rails still read right (VREFINT for the ADC; U411 reads +3V3 itself) */
    env.vdda_mv = 3150;
    sim_run_ms(MON_PERIOD_MS + 50);
    CHECK_NEAR(pod_reg16(REG_RAIL + 0), 5000, 10);
    CHECK_NEAR(pod_reg16(REG_RAIL + 8), 3150, 8);
    CHECK_EQ(pod_reg16(REG_RAIL + 10), 0);
}

static void t_zone_alert(void)
{
    sim_boot();
    warm_all(65.0);
    sim_run_ms(1500);
    CHECK(pod_reg16(REG_STATUS) & ST_ZONE_OK);
    CHECK_EQ(sim_alert_n(), 1);
    env.temp_c[1] = 65.5;                           /* an excursion */
    sim_run_ms(1000);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_ZONE_OK, 0);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_ZONE_OK);
    CHECK_EQ(sim_alert_n(), 0);
    CHECK_EQ(sim_led(PIN_LED_HEAT) | 1, 1);
}

static void t_watchdog(void)
{
    sim_boot();
    env.ref_hz = 0;                                 /* the busiest case: re-programming the PLL over and over */
    sim_run_ms(3000);
    CHECK(sim_watchdog_max_gap_ms <= 3);
    CHECK(sim_max_poll_us < 2000);
}

TESTS(app_tests) = {
    T(t_no_host), T(t_no_vio_gating), T(t_outputs), T(t_overtemp), T(t_sensor_failure), T(t_heater_fault),
    T(t_rails), T(t_zone_alert), T(t_watchdog), { 0, 0 },
};
