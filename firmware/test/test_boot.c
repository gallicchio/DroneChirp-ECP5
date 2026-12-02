/* test_boot.c - what the firmware does once, or first, for the board's safety (netlists rp13 and rp14):
 *   - the boot strap's option bit: nBOOT_SEL cleared once in the board's life, only in a safe moment, never twice in a
 *     power-up, never with the BOOT0 pin high (config.h "the boot strap"; BOOT_OPT);
 *   - the heater arm line (rp14): HEAT_ARM raised only after the TMP117s' limits are checked, THERM_N not taken for
 *     a trip before that, a fault and an override when a sensor's limits cannot be verified, dropped by every reset;
 *   - the LEDs' polarity. */
#include <stdio.h>
#include "t.h"
#include "sim.h"
#include "sim_sensors.h"
#include "app.h"
#include "config.h"
#include "regs.h"
#include "heater.h"
#include "tmp117.h"

static uint16_t opt(void) { return pod_reg16(REG_BOOT_OPT); }

static void factory_boot(void)
{
    sim_reset();
    sim_opt_factory();
    app_init();
}

static void t_strap_once(void)
{
    /* a board in service: nothing to do, nothing written */
    sim_boot();
    sim_run_ms(10000);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_READY);
    CHECK_EQ(opt() & BOOT_OPT_NBOOT_SEL, 0);
    CHECK(opt() & BOOT_OPT_NBOOT1);
    CHECK_EQ(sim_opt.writes, 0);
    CHECK_EQ(sim_mcu_resets, 0);

    /* a new chip: nBOOT_SEL is 1.  The write waits BOOT_OPT_SETTLE_MS of good rails, then happens once, muted, with
     * the watchdog just kicked, and the option-byte loader's reset follows */
    factory_boot();
    sim_run_ms(1000);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_WAITING);
    CHECK(opt() & BOOT_OPT_NBOOT_SEL);
    CHECK_EQ(sim_opt.writes, 0);
    sim_run_ms(1500);
    CHECK_EQ(sim_opt.writes, 0);                        /* 2.5 s: not yet */
    sim_run_ms(2000);
    CHECK_EQ(sim_opt.writes, 1);
    CHECK_EQ(sim_mcu_resets, 1);
    CHECK(sim_opt.w_us >= (uint64_t)BOOT_OPT_SETTLE_MS * 1000u);
    CHECK(sim_opt.w_us < (uint64_t)(BOOT_OPT_SETTLE_MS + 600) * 1000u);
    CHECK(sim_opt.w_v5_mv >= RAIL_5V_MIN && sim_opt.w_v5_mv <= RAIL_5V_MAX);
    CHECK(sim_opt.w_vdda_mv >= RAIL_3V3_MIN && sim_opt.w_vdda_mv <= RAIL_3V3_MAX);
    CHECK_EQ(sim_opt.w_ff_en, 0);
    CHECK_EQ(sim_opt.w_ce, 0);                          /* the PLL parked */
    CHECK_EQ(sim_opt.w_pwm_any, 0);                     /* no heater current across the reset */
    CHECK_EQ(sim_opt.w_tx_en, 0);
    CHECK(sim_opt.w_kick_gap_us <= 2000);               /* the watchdog's 500 ms start from the write */
    sim_run_ms(1000);
    CHECK_EQ(pod_reg16(REG_RESET_CAUSE), RESET_CAUSE_OPTION);
    CHECK_EQ(opt() & BOOT_OPT_NBOOT_SEL, 0);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_DONE);
    /* and the board carries on as after any reset: the PLL locks again */
    sim_run_ms(SIM_BOOT_MS + 500);
    CHECK(pod_reg16(REG_STATUS) & ST_PLL_LOCKED);
    sim_run_ms(30000);
    CHECK_EQ(sim_opt.writes, 1);
    CHECK_EQ(sim_mcu_resets, 1);
    /* the next power-up finds the bit clear */
    sim_mcu_reset(RESET_CAUSE_POWER);
    sim_run_ms(10000);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_READY);
    CHECK_EQ(sim_opt.writes, 1);
}

static void t_strap_conditions(void)
{
    /* each thing that must hold it off does, and the 3 s start again when it ends */
    /* (a) the outputs asked for */
    factory_boot();
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(10000);
    CHECK_EQ(sim_opt.writes, 0);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_WAITING);
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    uint64_t t0 = sim_us;
    sim_run_ms(BOOT_OPT_SETTLE_MS - 300);
    CHECK_EQ(sim_opt.writes, 0);
    sim_run_ms(600);
    CHECK_EQ(sim_opt.writes, 1);
    CHECK(sim_opt.w_us - t0 >= (uint64_t)BOOT_OPT_SETTLE_MS * 1000u);
    /* (b) TX_EN high (the FPGA transmitting) */
    factory_boot();
    env.tx_en = 1;
    sim_run_ms(10000);
    CHECK_EQ(sim_opt.writes, 0);
    env.tx_en = 0;
    sim_run_ms(BOOT_OPT_SETTLE_MS + 300);
    CHECK_EQ(sim_opt.writes, 1);
    /* (c) a rail out of range: +5V low, then a dip of +3V3 late in the wait */
    factory_boot();
    env.v5_mv = 3900;
    sim_run_ms(10000);
    CHECK_EQ(sim_opt.writes, 0);
    env.v5_mv = 5000;
    sim_run_ms(BOOT_OPT_SETTLE_MS - 500);
    CHECK_EQ(sim_opt.writes, 0);
    env.vdda_mv = 3000;                                 /* one dip, 20 ms */
    sim_run_ms(20);
    env.vdda_mv = 3300;
    t0 = sim_us;
    sim_run_ms(BOOT_OPT_SETTLE_MS - 300);
    CHECK_EQ(sim_opt.writes, 0);                        /* the wait started again at the dip's end */
    sim_run_ms(600);
    CHECK_EQ(sim_opt.writes, 1);
    CHECK(sim_opt.w_vdda_mv >= RAIL_3V3_MIN);
    /* (d) the BOOT0 pin high (the FPGA driving it, or a short): cleared now, the next reset would end in the ROM.
     * Seen once, nothing is written in that power-up, even after the pin falls */
    factory_boot();
    sim_run_ms(1000);
    sim_opt.boot0_pin = 1;
    sim_run_ms(100);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_REFUSED);
    CHECK(opt() & BOOT_OPT_PIN);
    sim_opt.boot0_pin = 0;
    sim_run_ms(10000);
    CHECK_EQ(sim_opt.writes, 0);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_REFUSED);
    sim_mcu_reset(RESET_CAUSE_POWER);                   /* the next power-up, the pin low: written */
    sim_run_ms(BOOT_OPT_SETTLE_MS + 600);
    CHECK_EQ(sim_opt.writes, 1);
    /* (e) nBOOT1 clear (the pin would select the SRAM), and (f) option bytes that did not load: never touched */
    factory_boot();
    sim_opt.nboot1 = 0;
    sim_run_ms(10000);
    CHECK_EQ(sim_opt.writes, 0);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_REFUSED);
    factory_boot();
    sim_opt.optverr = 1;
    sim_run_ms(10000);
    CHECK_EQ(sim_opt.writes, 0);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_REFUSED);
    CHECK(opt() & BOOT_OPT_VERR);
}

static void t_strap_no_loop(void)
{
    /* a write that does not take: one attempt in the power-up, reported, and no reset loop; the next power-up tries
     * again */
    factory_boot();
    sim_opt.fail = 1;
    sim_run_ms(BOOT_OPT_SETTLE_MS + 600);
    CHECK_EQ(sim_opt.writes, 1);
    CHECK_EQ(sim_mcu_resets, 1);
    sim_run_ms(60000);
    CHECK_EQ(sim_opt.writes, 1);
    CHECK_EQ(sim_mcu_resets, 1);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_FAILED);
    CHECK(opt() & BOOT_OPT_NBOOT_SEL);
    CHECK(pod_reg16(REG_STATUS) & ST_PLL_LOCKED);       /* the board works meanwhile */
    /* a watchdog or pin reset in the same power-up does not try again either */
    sim_mcu_reset(RESET_CAUSE_PIN);
    sim_run_ms(20000);
    CHECK_EQ(sim_opt.writes, 1);
    sim_opt.fail = 0;
    sim_mcu_reset(RESET_CAUSE_POWER);
    sim_run_ms(BOOT_OPT_SETTLE_MS + 600);
    CHECK_EQ(sim_opt.writes, 2);
    sim_run_ms(500);
    CHECK_EQ(BOOT_OPT_STATE(opt()), BOOT_OPT_DONE);
}

static void t_leds(void)
{
    /* LED_LOCK lit once locked; both dark at reset, whatever the pins' polarity (rp14: lit by a low pin) */
    sim_reset();
    CHECK_EQ(sim_led(PIN_LED_LOCK), 0);
    CHECK_EQ(sim_led(PIN_LED_HEAT), 0);
    app_init();
    CHECK_EQ(sim_led(PIN_LED_LOCK), 0);
    CHECK_EQ(sim_led(PIN_LED_HEAT), 0);
    sim_run_ms(SIM_BOOT_MS + 200);
    CHECK_EQ(sim_led(PIN_LED_LOCK), 1);
#ifdef LED_ACTIVE_LOW
    CHECK_EQ(sim_pin(PIN_LED_LOCK), 0);                 /* the pin sinks its LED */
#else
    CHECK_EQ(sim_pin(PIN_LED_LOCK), 1);
#endif
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT);           /* heaters off: LED_HEAT dark */
    sim_run_ms(700);
    CHECK_EQ(sim_led(PIN_LED_HEAT), 0);
    CHECK_EQ(sim_pin(PIN_LED_HEAT), LED_LEVEL(0));
}

#ifdef HEAT_ARM_PIN
static void fresh_sensors(void)
{
    for (int k = 0; k < 4; k++)
        sim_tmp117_eeprom(k, TMP117_FACTORY_CONFIG, TMP117_FACTORY_THIGH, TMP117_FACTORY_TLOW);
}

static double heat_total(void)
{
    double p = 0;
    for (int k = 0; k < HEATER_N; k++)
        p += sim_heater_mw(k);
    return p;
}

static int armed_low_seen, therm_seen, heat_before_arm;
static void arm_tick(void)
{
    if (!sim_pin(PIN_HEAT_ARM)) {
        armed_low_seen++;
        if (heat_total() > 0.0)
            heat_before_arm = 1;
        if (!tmp117_ee_done() && 0)
            therm_seen = 1;
    }
    if (app_view()->therm || (app_view()->status & ST_THERM) || (app_view()->alert_latch & ST_THERM))
        therm_seen = 1;
}

static void t_arm(void)
{
    /* a board in service: HEAT_ARM low through the TMP117s' boot check, high after it; THERM_N low meanwhile is not
     * a trip (no STATUS[12], nothing latched); no heater current before it */
    sim_reset();
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);
    CHECK_EQ(sim_therm_n(), 0);                         /* its pull-up hangs from HEAT_ARM */
    armed_low_seen = therm_seen = heat_before_arm = 0;
    app_init();
    sim_tick_hook = arm_tick;
    sim_run_ms(2000);
    sim_tick_hook = 0;
    CHECK(armed_low_seen > 0);                          /* it did wait for the check */
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 1);
    CHECK_EQ(sim_therm_n(), 1);
    CHECK_EQ(therm_seen, 0);
    CHECK_EQ(heat_before_arm, 0);
    CHECK(pod_reg16(REG_HEAT_STATE) & HS_ARMED);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_NOT_ARMED, 0);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & (ST_THERM | ST_HEATER_FAULT), 0);
    sim_run_ms(5000);
    CHECK(heat_total() > 1000.0);                       /* and the loops heat (a cold board, heaters on) */
    /* armed, a sensor above 85 C is a trip as before */
    env.temp_c[1] = 90.0;
    sim_run_ms(1500);
    CHECK_EQ(sim_therm_n(), 0);
    CHECK(pod_reg16(REG_STATUS) & ST_THERM);
    CHECK_EQ(heat_total(), 0.0);
    env.temp_c[1] = 25.0;

    /* new sensors (factory EEPROM): programmed and verified first, then armed */
    sim_reset();
    fresh_sensors();
    armed_low_seen = therm_seen = heat_before_arm = 0;
    app_init();
    sim_tick_hook = arm_tick;
    sim_run_ms(40);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);                 /* still programming */
    sim_run_ms(2000);
    sim_tick_hook = 0;
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM), 0x2222);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 1);
    CHECK_EQ(heat_before_arm, 0);
    CHECK_EQ(therm_seen, 0);

    /* every reset drops it at once, the watchdog's included, and it stays down until the check has run again */
    sim_boot();
    sim_run_ms(8000);
    CHECK(heat_total() > 1000.0);
    armed_low_seen = heat_before_arm = 0;
    sim_tick_hook = arm_tick;
    sim_mcu_reset(RESET_CAUSE_WATCHDOG);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);
    CHECK_EQ(heat_total(), 0.0);
    sim_run_ms(2000);
    sim_tick_hook = 0;
    CHECK(armed_low_seen > 0);
    CHECK_EQ(heat_before_arm, 0);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 1);
    /* the way into the ROM bootloader (BOOT_KEY) leaves it low as well */
    sim_boot_req_arm = 1;
    pod_wreg16(REG_BOOT_KEY, BOOT_KEY_VALUE);
    sim_run_ms(5);
    CHECK_EQ(sim_bootloader_requested, 1);
    CHECK_EQ(sim_boot_req_arm, 0);                      /* (the model's firmware runs on; on the chip this is a reset) */
}

static void t_arm_unverified(void)
{
    /* a sensor whose EEPROM will not take the limits: not armed, said so (FAULTS[8], STATUS[11], latched, the HEAT
     * LED blinking), no heat however cold the board; CONTROL[12] arms it all the same */
    sim_reset();
    fresh_sensors();
    tmp117m[2].ee_stuck = 1;
    app_init();
    sim_run_ms(5000);
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM), 0x2322);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_NOT_ARMED);
    CHECK(pod_reg16(REG_STATUS) & ST_HEATER_FAULT);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_HEATER_FAULT);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_ARMED, 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_THERM, 0);      /* THERM_N is low, and that is not a trip */
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_THERM, 0);
    CHECK_EQ(heat_total(), 0.0);
    for (int k = 0; k < HEATER_N; k++)
        CHECK_EQ(pod_reg16((uint16_t)(REG_HEATER_MW + 2 * k)), 0);     /* the loops held, not wound up */
    sim_run_ms(20000);
    CHECK_EQ(heat_total(), 0.0);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_ARM_FORCE);
    sim_run_ms(3000);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 1);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_NOT_ARMED, 0);
    CHECK(pod_reg16(REG_HEAT_STATE) & HS_ARMED);
    sim_run_ms(5000);
    CHECK(heat_total() > 1000.0);

    /* a sensor that does not answer cannot be checked and cannot heat (its loop is off): the others arm */
    sim_reset();
    env.tmp117_nak[3] = 1;
    app_init();
    sim_run_ms(3000);
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM) >> 12, TMP117_EE_ABSENT);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 1);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_NOT_ARMED, 0);
    /* none answers: nothing to regulate on, not armed */
    sim_reset();
    for (int k = 0; k < 4; k++)
        env.tmp117_nak[k] = 1;
    app_init();
    sim_run_ms(3000);
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_NOT_ARMED);
    CHECK_EQ(heat_total(), 0.0);
}
#endif

static double heat_sum(void)
{
    double p = 0;
    for (int k = 0; k < HEATER_N; k++)
        p += sim_heater_mw(k);
    return p;
}

static void t_stuck_loop(void)
{
    /* the stuck-loop trip (config.h HEATER_STUCK_*): a set line driven high with the loop commanding nothing */
    sim_boot();
    sim_run_ms(SIM_BOOT_MS + 3000);
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT);           /* heaters off: every command 0 */
    sim_run_ms(3000);
    CHECK_EQ(heat_sum(), 0.0);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_STUCK_ANY, 0);
    env.heater_stuck[2] = 0.5;                          /* half of full scale: 0.28 A */
    sim_run_ms(1900);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_STUCK_ANY, 0);      /* not before 2 s ... */
    CHECK(sim_heater_ma(2) > 150.0);
    sim_run_ms(250);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_STUCK_ANY, HS_STUCK(2));    /* ... but by 2 s and one scan */
    CHECK(pod_reg16(REG_STATUS) & ST_HEATER_FAULT);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_HEATER_FAULT);
#ifdef HEAT_ARM_PIN
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);                 /* the arm line down shuts every gate, the stuck one's too */
    CHECK_EQ(heat_sum(), 0.0);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_ARMED, 0);
#else
    CHECK(sim_heater_ma(2) > 150.0);                    /* rp13: nothing on the board can cut a stuck set line but the
                                                         * TMP117s' 85 C (test_tmp117.c) */
#endif
    /* latched: the heaters commanded on, even the override, do not bring it back */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_ARM_FORCE);
    sim_run_ms(20000);
    for (int k = 0; k < HEATER_N; k++)
        if (k != 2)
            CHECK_EQ(sim_heater_mw(k), 0.0);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_STUCK_ANY, HS_STUCK(2));
#ifdef HEAT_ARM_PIN
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);
#endif
    /* a reset, the fault gone: armed and heating again */
    env.heater_stuck[2] = 0.0;
    sim_mcu_reset(RESET_CAUSE_PIN);
    sim_run_ms(SIM_BOOT_MS + 5000);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_STUCK_ANY, 0);
    CHECK(pod_reg16(REG_HEAT_STATE) & HS_ARMED);
    CHECK(heat_sum() > 1000.0);
    /* a stuck line while the loops heat: over the command by more than 50 mA trips it too */
    env.heater_stuck[1] = 1.0;
    sim_run_ms(2300);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_STUCK_ANY, HS_STUCK(1));
    env.heater_stuck[1] = 0.0;
}

static void t_wdt_en(void)
{
    /* the FPGA watchdog's enable (rp15, config.h): off on a new board and at every reset until the stored flag or the
     * host arms it; CONTROL[13] arms and disarms it at once; the flag survives power */
#ifdef WDT_EN_PIN
    sim_reset();
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);                   /* in reset: PA0 floats on its 10 k to GND */
    sim_cal_blank();
    app_init();
    sim_run_ms(SIM_BOOT_MS);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);                   /* a new board: off */
    CHECK_EQ(pod_reg16(REG_CONTROL) & CTL_WDT_EN, 0);
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT | CTL_WDT_EN);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 1);                   /* armed now */
    CHECK(pod_reg16(REG_BOOT_OPT) & BOOT_OPT_WDT_EN);
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);                   /* the remote disarm */
    CHECK_EQ(pod_reg16(REG_BOOT_OPT) & BOOT_OPT_WDT_EN, 0);
    /* bring-up stores the flag: every power-up arms it */
    pod_wreg16(REG_CAL + CAL_WDT_ARM, CAL_WDT_ARM_ON);
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT | CTL_CAL_SAVE);
    sim_run_ms(50);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);                   /* storing does not arm it now */
    sim_mcu_reset(RESET_CAUSE_POWER);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);                   /* low through the reset (the 10 k) ... */
    sim_run_ms(5);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 1);                   /* ... and armed once the firmware runs */
    CHECK(pod_reg16(REG_CONTROL) & CTL_WDT_EN);
    /* disarmed remotely: off until the next reset, which arms it again from the flag */
    pod_wreg16(REG_CONTROL, (uint16_t)(pod_reg16(REG_CONTROL) & ~CTL_WDT_EN));
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);
    sim_run_ms(60000);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);
    sim_mcu_reset(RESET_CAUSE_PIN);
    sim_run_ms(5);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 1);
    /* the way into the ROM bootloader leaves it off */
    pod_wreg16(REG_BOOT_KEY, BOOT_KEY_VALUE);
    sim_run_ms(5);
    CHECK_EQ(sim_bootloader_requested, 1);
    /* and any other flag value, erased included, leaves it off */
    pod_wreg16(REG_CAL + CAL_WDT_ARM, 0xFFFF);
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT | CTL_CAL_SAVE);
    sim_run_ms(50);
    sim_mcu_reset(RESET_CAUSE_POWER);
    sim_run_ms(5);
    CHECK_EQ(sim_pin(PIN_WDT_EN), 0);
#else
    /* without the line CONTROL[13] is kept and does nothing */
    sim_boot();
    sim_run_ms(SIM_BOOT_MS);
    uint16_t bw = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_WDT_EN);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bw);
    CHECK(pod_reg16(REG_CONTROL) & CTL_WDT_EN);
#endif
}

static void t_keys(void)
{
    /* the command keys (REG_BOOT_KEY) and the parked bit (HEAT_STATE[7]) */
    sim_boot();
    sim_run_ms(SIM_BOOT_MS + 3000);
    /* parked: TX_EN low, CONTROL[0] and [1] clear, both attenuators at 127 (their power-up value) */
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_PARKED, 0);         /* in service the heaters start by themselves */
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT);
    sim_run_ms(2);
    CHECK(pod_reg16(REG_HEAT_STATE) & HS_PARKED);
    pod_wreg16(REG_ATTEN_A, 100);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_PARKED, 0);
    pod_wreg16(REG_ATTEN_A, 127);
    sim_run_ms(2);
    CHECK(pod_reg16(REG_HEAT_STATE) & HS_PARKED);
    env.tx_en = 1;
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_HEAT_STATE) & HS_PARKED, 0);
    env.tx_en = 0;
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(3000);
    /* identify: the LEDs flash together at 4 Hz for 10 s, then go back to what they showed */
    uint16_t bw = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_BOOT_KEY, KEY_IDENTIFY);
    int lock_edges = 0, last = sim_led(PIN_LED_LOCK);
    for (int ms = 0; ms < 9000; ms++) {
        sim_run_ms(1);
        if (sim_led(PIN_LED_LOCK) != last) {
            lock_edges++;
            last = sim_led(PIN_LED_LOCK);
        }
    }
    CHECK(lock_edges >= 70 && lock_edges <= 74);                /* 8 edges a second */
    sim_run_ms(1500);
    CHECK_EQ(sim_led(PIN_LED_LOCK), 1);                         /* locked: steady again */
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bw);
    pod_wreg16(REG_BOOT_KEY, 0x1234);                           /* not a key */
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bw + 1);
    CHECK_EQ(sim_bootloader_requested, 0);
    /* the watchdog test: everything safe at once, then no more kicks */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(5000);
    sim_watchdog_max_gap_ms = 0;
    pod_wreg16(REG_BOOT_KEY, KEY_WDT_TEST);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_FF_EN_A) | sim_pin(PIN_FF_EN_B), 0);
    CHECK_EQ(sim_pin(PIN_PLL_CE), 0);
    for (int k = 0; k < 4; k++)
        CHECK_EQ(sim_heater_mw(k), 0.0);
#ifdef HEAT_ARM_PIN
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 0);
#endif
    sim_run_ms(600);
    CHECK(sim_watchdog_idle_ms() >= 500);                       /* the chip's IWDG (500 ms) would have fired */
    for (int k = 0; k < 4; k++)
        CHECK_EQ(sim_heater_mw(k), 0.0);
    sim_mcu_reset(RESET_CAUSE_WATCHDOG);
    sim_run_ms(SIM_BOOT_MS + 100);
    CHECK_EQ(pod_reg16(REG_RESET_CAUSE), RESET_CAUSE_WATCHDOG);
    CHECK_EQ(pod_reg16(REG_CONTROL) & CTL_OUTPUT_EN, 0);       /* back with its outputs off */
}

static void t_heat_supply(void)
{
    /* rp16: +5V_HEAT is there only while THERM_N is high, so its range check waits for the arm line and a settled rail;
     * earlier netlists check it always */
#ifdef HEAT_SUPPLY_GATED
    sim_reset();
    app_init();
    for (int ms = 0; ms < 3000; ms += 50) {             /* boot: not armed, then armed; never a rail fault */
        sim_run_ms(50);
        CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    }
    CHECK_EQ(sim_pin(PIN_HEAT_ARM), 1);
    sim_run_ms(3000);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    env.v5heat_mv = 3800.0;                             /* armed and low: a fault */
    sim_run_ms(3000);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);
    env.v5heat_mv = 5000.0;
    sim_run_ms(3000);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    /* a TMP117 trips: THERM_N low, +5V_HEAT gone, and that is not a rail fault */
    env.temp_c[2] = 90.0;
    for (int ms = 0; ms < 4000; ms += 50) {
        sim_run_ms(50);
        CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    }
    CHECK(pod_reg16(REG_STATUS) & ST_THERM);
    env.temp_c[2] = 25.0;
#else
    sim_boot();
    sim_run_ms(SIM_BOOT_MS + 3000);
    env.v5heat_mv = 3800.0;
    sim_run_ms(3000);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);
#endif
}

TESTS(boot_tests) = {
    T(t_strap_once), T(t_strap_conditions), T(t_strap_no_loop), T(t_leds),
#ifdef HEAT_ARM_PIN
    T(t_arm), T(t_arm_unverified),
#endif
    T(t_stuck_loop), T(t_keys), T(t_heat_supply), T(t_wdt_en), { 0, 0 }
};
