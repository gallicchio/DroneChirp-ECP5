/* test_monitor.c - rail and temperature telemetry (monitor.c) against sim.c's INA3221, INA226 and TMP1075 models on
 * the sensors' I2C bus, shared with the TMP117s (sensbus.c): the readings in the registers (INTERFACES_POD.md 3.6,
 * INTERFACES.md 3.1 and 4), the limits and their STATUS bits, RAIL_BAD and the alert latch, the GNSS LNAs' rail and
 * its sanity flag, U411 remapped to the board's whole +5V and +3V3, the new chips (U1309 and U1310 at 0x42/0x43, the
 * INA226 at 0x44) channel by channel with each one's limits, a missing or wrong chip, an INA that lost its
 * configuration, the rail gating on U410, and the bus sharing. */
#include <stdio.h>
#include <string.h>
#include "t.h"
#include "sim.h"
#include "app.h"
#include "config.h"
#include "regs.h"
#include "i2c_clear.h"
#include "monitor.h"
#include "sensbus.h"
#include "tmp117.h"
#include "lmx2572.h"

#define CYCLE MON_PERIOD_MS

static int16_t s16(uint16_t off) { return (int16_t)pod_reg16(off); }

/* run until n more telemetry cycles have finished, as test_power.c's: it returns at a cycle's end, so a change made
 * then is seen by the next whole cycle.  (A fixed CYCLE + 50 ms after a change at an arbitrary phase held only for
 * some phases: a simulated cycle lasts about 175 ms, at about 3 ms a transaction, and the CC lines' ADC added since
 * 2026-11-27 moved the phase) */
static void run_cycles(int n)
{
    uint32_t c0 = monitor_cycles();
    for (int t = 0; t < n * (CYCLE + 400) && monitor_cycles() - c0 < (uint32_t)n; t++)
        sim_run_ms(1);
}

static void boot_settled(void)
{
    sim_boot();
    sim_run_ms(SIM_BOOT_MS + 2 * CYCLE);
}

static void t_devices_and_readings(void)
{
    sim_boot();
    sim_run_ms(30);
    pod_wreg16(REG_CONTROL, CONTROL_RUN & ~CTL_HEATERS_ON);   /* no heater current: +5V's exact */
    sim_run_ms(SIM_BOOT_MS + 2 * CYCLE);
    for (int k = 0; k < MON_NDEV; k++) {
        CHECK(monitor_ok(k));
        CHECK_EQ(monitor_fault(k), 0);
    }
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_MONS, 0);
    CHECK_EQ(pod_reg16(REG_FAULTS2), 0);
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & (ST_MON_FAULT | ST_GNSS_BAD | ST_RAIL_BAD | ST_USB_LIMIT), 0);
    /* the INA3221s: configured (they came up at 7127h, AVG 1) and found so on the next cycle; the INA226 likewise
     * (4127h to 4527h) */
    static const int inas[4] = { MON_U410, MON_U411, MON_U1309, MON_U1310 };
    for (int i = 0; i < 4; i++) {
        CHECK_EQ(sim_ina_config(inas[i]), MON_INA_CONFIG);
        CHECK_EQ(monitor_ina_config_seen(inas[i]), MON_INA_CONFIG);
    }
    static const int i226s[3] = { MON_U1302, MON_U1420, MON_U1312 };
    for (int i = 0; i < 3; i++) {
        CHECK_EQ(sim_ina_config(i226s[i]), MON_INA226_CONFIG);
        CHECK_EQ(monitor_ina_config_seen(i226s[i]), MON_INA226_CONFIG);
    }
    /* RAIL[0..5]: +5V and +3V3 (the board's whole rails) from U411, the three regulators from U410 (8 mV LSB);
     * slot 5, the pod's VIO, reads 0 */
    CHECK_NEAR(pod_reg16(REG_RAIL + 0), 5000, 8);
    CHECK_NEAR(pod_reg16(REG_RAIL + 2), 3300, 8);
    CHECK_NEAR(pod_reg16(REG_RAIL + 4), 3300, 8);
    CHECK_NEAR(pod_reg16(REG_RAIL + 6), 2500, 8);
    CHECK_NEAR(pod_reg16(REG_RAIL + 8), 3300, 8);
    CHECK_NEAR(pod_reg16(REG_RAIL + 10), 0, 10);
    /* currents: 40 uV shunt LSB, so 0.8 mA through 50 mohm, 2 mA through U411 ch1's 20 mohm, 4 mA through its ch2's
     * 10 mohm (the pod's 3.3 V input had 50 mohm) */
    CHECK_NEAR(s16(REG_RAIL_MA + 0), sim_i5_ma(), 2);
    CHECK_NEAR(s16(REG_RAIL_MA + 0), 1600, 2);
    CHECK_NEAR(s16(REG_RAIL_MA + 2), 70, 1);
    CHECK_NEAR(s16(REG_RAIL_MA + 4), 120, 1);
    CHECK_NEAR(s16(REG_RAIL_MA + 6), 350, 1);
    CHECK_NEAR(s16(REG_RAIL_MA + 8), 1500, 2);
    /* +2V8_GNSS: S3 undriven, so the LP5907 and the eight LNAs are off: 0 V, 0 mA, no fault */
    CHECK_NEAR(s16(REG_GNSS_MV), 0, 8);
    CHECK_NEAR(s16(REG_GNSS_MA), 0, 1);
    /* the gateware raises S3: 2.80 V (8 mV LSB) and 37 mA (40 uV through 50 mohm: 0.8 mA) */
    run_cycles(1);
    env.gnss_mv = 2800;
    env.i_gnss_ma = 37;
    run_cycles(1);
    CHECK_NEAR(s16(REG_GNSS_MV), 2800, 8);
    CHECK_NEAR(s16(REG_GNSS_MA), 37, 1);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_GNSS_BAD, 0);
    /* the input power: the drone's, VIN x I_VIN (the buck's 5.02 V x 1.6 A over its efficiency), USB's nothing */
    CHECK_NEAR(pod_reg16(REG_POWER_IN_MW), env.vin_mv * sim_vin_ma() / 1000.0, 15);
    CHECK_NEAR(pod_reg16(REG_POWER_IN_MW), 5020 * 1600 / 1000 / SIM_BUCK_EFFICIENCY, 15);
    /* the TMP1075s, 0.0625 C steps, and never their 0 C before the first conversion */
    static const double tx[4] = { 30.0, 62.0, 63.0, 28.0 };
    for (int k = 0; k < 4; k++)
        CHECK_NEAR(s16((uint8_t)(REG_TEMP_X + 2 * k)), tx[k] * 100.0, 7);
    env.tx_temp_c[2] = -12.3;
    sim_run_ms(CYCLE + 50);
    CHECK_NEAR(s16(REG_TEMP_X + 4), -1230, 7);
    /* the heaters' current shows on +5V_HEAT (INA226 0x46), in HEAT_PWR_MW and in the input power, not on +5V */
    uint16_t p0 = pod_reg16(REG_POWER_IN_MW);
    CHECK_NEAR(s16(REG_HEAT_PWR_MW), 0, 1);
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(8000);
    CHECK_NEAR(s16(REG_RAIL_MA + 0), 1600, 2);
    CHECK(s16(REG_RAILX_MA + 2 * RAILX_5V_HEAT) > 500);
    CHECK_NEAR(s16(REG_RAILX_MA + 2 * RAILX_5V_HEAT), sim_iheat_ma(), 50);   /* the heaters ramp between a reading and the check */
    CHECK_NEAR(s16(REG_HEAT_PWR_MW), sim_iheat_ma() * 5.0, 250);
    CHECK(s16(REG_HEAT_PWR_MW) > 2500);
    CHECK(pod_reg16(REG_POWER_IN_MW) > p0 + 2500);
    CHECK_EQ(sim_i2c2_overlaps, 0);
}

static void gnss(double mv, double ma) { env.gnss_mv = mv; env.i_gnss_ma = ma; }

static void t_limits(void)
{
    boot_settled();
    /* +2V8_GNSS sagging with the LNAs on: STATUS[15] after two cycles, the alert latch and ALERT_N; not a rail
     * fault, and never the reserved STATUS[13] */
    gnss(2800, 37);
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_GNSS_BAD, 0);
    CHECK_EQ(sim_alert_n(), 1);
    gnss(2600, 37);
    sim_run_ms(CYCLE / 2);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_GNSS_BAD, 0);
    sim_run_ms(2 * CYCLE + 50);
    CHECK(pod_reg16(REG_STATUS) & ST_GNSS_BAD);
    CHECK_EQ(pod_reg16(REG_STATUS) & (ST_RAIL_BAD | (1u << 13)), 0);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_GNSS_BAD);
    CHECK_EQ(sim_alert_n(), 0);
    CHECK_NEAR(s16(REG_GNSS_MV), 2600, 8);
    CHECK_NEAR(s16(REG_GNSS_MA), 37, 1);
    /* too high is out too */
    gnss(3000, 37);
    sim_run_ms(2 * CYCLE + 50);
    CHECK(pod_reg16(REG_STATUS) & ST_GNSS_BAD);
    CHECK_NEAR(s16(REG_GNSS_MV), 3000, 8);
    /* back in range: STATUS clears after two cycles, the latch holds until the host clears it */
    gnss(2800, 37);
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_GNSS_BAD, 0);
    CHECK_EQ(sim_alert_n(), 0);
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    sim_run_ms(2);
    CHECK_EQ(sim_alert_n(), 1);
    /* one bad cycle (a switch-on caught inside one average) is tolerated */
    gnss(1400, 20);
    sim_run_ms(CYCLE);
    gnss(2800, 37);
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_GNSS_BAD, 0);
    /* the limits: 2.7-2.9 V in; and off (0 V, no current), or out of range at 5 mA or less, is no fault: the pMCU
     * cannot see S3, and an LDO coming up or going down carries little */
    static const struct { double mv, ma; int bad; } g[] = {
        { 2712, 37, 0 }, { 2888, 37, 0 }, { 2648, 37, 1 }, { 2952, 37, 1 }, { 0, 0, 0 }, { 1200, 4, 0 },
        { 1200, 8, 1 }, { 0, 40, 1 },
    };
    for (unsigned i = 0; i < sizeof g / sizeof g[0]; i++) {
        gnss(g[i].mv, g[i].ma);
        sim_run_ms(3 * CYCLE);
        CHECK_EQ((pod_reg16(REG_STATUS) & ST_GNSS_BAD) != 0, g[i].bad);
    }
    gnss(0, 0);
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_GNSS_BAD, 0);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & (1u << 13), 0);
    /* +3V3_RF failing alone (only U410 sees it): STATUS[6] and the latch; the attenuators, which power up at
     * 31.75 dB when it returns, are sent again once U410 reads it back in range */
    pod_wreg16(REG_ATTEN_A, 40);
    sim_run_ms(2);
    CHECK_EQ(sim_atten(0), 40);
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    env.ldo_fail[1] = 1;
    sim_run_ms(3 * CYCLE);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_RAIL_BAD);
    CHECK_EQ(app_view()->rf_rail_ok, 0);
    CHECK_NEAR(pod_reg16(REG_RAIL + 4), 0, 8);
    CHECK_NEAR(s16(REG_RAIL_MA + 4), 0, 1);
    CHECK_EQ(pll_locked(), 1);                      /* the PLL's rail is fine: it carries on */
    env.ldo_fail[1] = 0;
    sim_run_ms(4 * CYCLE);
    CHECK_EQ(app_view()->rf_rail_ok, 1);
    CHECK_EQ(sim_atten(0), 40);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    /* the regulated rails at +-5 %: +2V5_CML at 2.40 V is in, 2.35 V out */
    env.v2v5_mv = 2400;
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    env.v2v5_mv = 2350;
    sim_run_ms(3 * CYCLE);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);
    CHECK_NEAR(pod_reg16(REG_RAIL + 6), 2350, 8);
    env.v2v5_mv = 2500;
}

static void t_missing_and_wrong(void)
{
    /* a TMP1075 that does not answer: failed after three cycles, its reading withheld (8000h), the others fine */
    sim_reset();
    env.mon_nak[MON_U511] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_MON(MON_U511));
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_MONS, FAULT_MON(MON_U511));
    CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_MON_FAULT);
    CHECK_EQ(pod_reg16(REG_TEMP_X + 2), MON_NA);
    CHECK_NEAR(s16(REG_TEMP_X + 0), 3000, 7);
    CHECK_NEAR(s16(REG_TEMP_X + 4), 6300, 7);
    /* it starts answering: eight good cycles clear the fault */
    env.mon_nak[MON_U511] = 0;
    sim_run_ms(4 * CYCLE);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_MON(MON_U511));
    sim_run_ms(6 * CYCLE);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_MONS, 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_MON_FAULT, 0);
    CHECK_NEAR(s16(REG_TEMP_X + 2), 6200, 7);

    /* U411 answers with the wrong ID: failed; +5V and the 3.3 V input fall back to the ADC, its other readings
     * are withheld, and an unknown +2V8_GNSS raises no GNSS fault (even one that would be bad) */
    sim_reset();
    env.mon_wrong_id[MON_U411] = 1;
    gnss(2500, 37);
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_MON(MON_U411));
    CHECK_NEAR(pod_reg16(REG_RAIL + 0), 5000, 5);
    CHECK_NEAR(pod_reg16(REG_RAIL + 8), 3300, 5);
    CHECK_EQ(pod_reg16(REG_RAIL_MA + 0), MON_NA);
    CHECK_EQ(pod_reg16(REG_RAIL_MA + 8), MON_NA);
    CHECK_EQ(pod_reg16(REG_GNSS_MV), MON_NA);
    CHECK_EQ(pod_reg16(REG_GNSS_MA), MON_NA);
    CHECK_NEAR(pod_reg16(REG_POWER_IN_MW), env.vin_mv * sim_vin_ma() / 1000.0, 300);  /* the INA226's: unaffected (the
                                                                                         * heaters ramp meanwhile) */
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_GNSS_BAD, 0);
    CHECK_NEAR(s16(REG_RAIL_MA + 2), 70, 1);        /* U410 unaffected */

    /* U410 missing: its rails read 0 (+3V3_PLL, +3V3_RF) or the ADC's (+2V5_CML), its currents 8000h; the PLL and
     * the attenuators fall back to +5V in range for LDO_SETTLE_MS */
    sim_reset();
    env.mon_nak[MON_U410] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_MON(MON_U410));
    CHECK_EQ(pod_reg16(REG_RAIL + 2), 0);
    CHECK_EQ(pod_reg16(REG_RAIL + 4), 0);
    CHECK_NEAR(pod_reg16(REG_RAIL + 6), 2500, 5);
    for (int r = 1; r <= 3; r++)
        CHECK_EQ(pod_reg16((uint8_t)(REG_RAIL_MA + 2 * r)), MON_NA);
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(lmx.abs_max_violations, 0);
    CHECK_EQ(app_view()->rf_rail_ok, 1);
    CHECK_EQ(sim_i2c2_overlaps, 0);
}

static void t_ina_reconfigured(void)
{
    /* an INA3221 back at its reset configuration (a supply glitch): seen and rewritten on the next cycle */
    boot_settled();
    run_cycles(1);
    sim_ina_power_cycle(1);
    CHECK_EQ(sim_ina_config(1), 0x7127);
    run_cycles(1);
    CHECK_EQ(monitor_ina_config_seen(1), 0x7127);
    CHECK_EQ(sim_ina_config(1), MON_INA_CONFIG);
    run_cycles(1);
    CHECK_EQ(monitor_ina_config_seen(1), MON_INA_CONFIG);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_MONS, 0);
}

static void t_bus_shared(void)
{
    /* the TMP117s keep their 250 ms cycle with the telemetry on the same bus, and no transaction ever starts over
     * another */
    boot_settled();
    uint32_t t0 = tmp117_cycles(), m0 = monitor_cycles(), x0 = sim_i2c2_transactions;
    sim_run_ms(10000);
    CHECK_NEAR(tmp117_cycles() - t0, 10000 / TMP117_PERIOD_MS, 2);
    CHECK_NEAR(monitor_cycles() - m0, 10000 / MON_PERIOD_MS, 2);
    CHECK(sim_i2c2_transactions - x0 >= 40 * 4 + 40 * (4 * 7 + 3 + 4));
    CHECK_EQ(sim_i2c2_overlaps, 0);
    for (int k = 0; k < TMP117_N; k++)
        CHECK(tmp117_valid(k));
    /* slow transactions (5 ms each, the bus held throughout; a real one takes 0.5-2 ms at 100 kHz, and the bus is
     * about 16 % busy in all): the TMP117s keep their rate; the telemetry, sharing the bus with the IMU's 50 Hz and the
     * slow sensors, stretches its cycles but completes them; nothing overlaps */
    env.i2c2_busy_polls = 3;
    t0 = tmp117_cycles();
    m0 = monitor_cycles();
    sim_run_ms(10000);
    printf("    5 ms transactions: %u telemetry cycles in 10 s\n", (unsigned)(monitor_cycles() - m0));
    CHECK_EQ(sim_i2c2_overlaps, 0);
    CHECK_NEAR(tmp117_cycles() - t0, 10000 / TMP117_PERIOD_MS, 3);
    CHECK(monitor_cycles() - m0 >= 20);
    for (int k = 0; k < TMP117_N; k++)
        CHECK(tmp117_valid(k));
    for (int k = 0; k < MON_NDEV; k++)
        CHECK(monitor_ok(k));
    /* very slow ones (12 ms, 25 times a real one): the two cycles collide, each waits its turn; the TMP117s, the
     * heaters' sensors, keep their 4 Hz; the telemetry's 37 operations no longer fit in 250 ms, so its cycles
     * stretch, but each still completes and no chip is marked failed */
    env.i2c2_busy_polls = 10;
    uint32_t tk0 = sb_taken_count();
    t0 = tmp117_cycles();
    m0 = monitor_cycles();
    sim_run_ms(10000);
    printf("    12 ms transactions: %u starts turned away, %u telemetry cycles in 10 s\n",
           (unsigned)(sb_taken_count() - tk0), (unsigned)(monitor_cycles() - m0));
    CHECK(sb_taken_count() > tk0 + 20);
    CHECK_EQ(sim_i2c2_overlaps, 0);
    CHECK_NEAR(tmp117_cycles() - t0, 10000 / TMP117_PERIOD_MS, 3);
    CHECK(monitor_cycles() - m0 >= 5);
    for (int k = 0; k < TMP117_N; k++)
        CHECK(tmp117_valid(k));
    for (int k = 0; k < MON_NDEV; k++)
        CHECK(monitor_ok(k));
    env.i2c2_busy_polls = 0;                            /* the default: each transaction its own time */
    /* sensbus itself, on an idle bus (no firmware running): a second owner is turned away while the first holds
     * the bus, and the bus is free after */
    sim_reset();
    sb_init();
    static uint8_t w[1] = { 0 }, r[2];
    CHECK_EQ(sb_start(SB_TMP117, 0x48, w, 1, r, 2, 0), SB_STARTED);
    CHECK_EQ(sb_start(SB_MONITOR, 0x40, w, 1, r, 2, 0), SB_TAKEN);
    CHECK_EQ(sb_owner(), SB_TMP117);
    while (sb_poll(SB_TMP117, 0) == I2CM_BUSY) { }
    CHECK_EQ(sb_owner(), SB_NONE);
    CHECK_EQ(sb_start(SB_MONITOR, 0x40, w, 1, r, 2, 0), SB_STARTED);
    CHECK_EQ(sb_poll(SB_TMP117, 0), I2CM_ERR);          /* not its transaction */
    while (sb_poll(SB_MONITOR, 0) == I2CM_BUSY) { }
    CHECK_EQ(sim_i2c2_overlaps, 0);
}


/* ---- DroneChirp-ECP5's new telemetry: U1309 (0x42), U1310 (0x43), the INA226 (0x44), U411 remapped ------------------ */

static int16_t rx_mv(int k) { return (int16_t)pod_reg16((uint16_t)(REG_RAILX_MV + 2 * k)); }
static int16_t rx_ma(int k) { return (int16_t)pod_reg16((uint16_t)(REG_RAILX_MA + 2 * k)); }

static void t_new_channels(void)
{
    /* each new channel against the model, on the drone, heaters off so the currents hold still */
    sim_boot();
    sim_run_ms(30);
    pod_wreg16(REG_CONTROL, CONTROL_RUN & ~CTL_HEATERS_ON);
    sim_run_ms(SIM_BOOT_MS + 2 * CYCLE);
    CHECK(monitor_ok(MON_U1309) && monitor_ok(MON_U1310) && monitor_ok(MON_U1302));
    /* the drone input on the INA226: 1.25 mV and 2.5 uV / 10 mohm = 0.25 mA steps */
    CHECK_NEAR(rx_mv(RAILX_VIN), 12000, 2);
    CHECK_NEAR(rx_ma(RAILX_VIN), sim_vin_ma(), 1);
    CHECK_NEAR(rx_ma(RAILX_VIN), 5020.0 * 1600 / SIM_BUCK_EFFICIENCY / 12000, 1);
    /* U1309: VBUS (no USB: 0, 0), +1V2 (10 mohm: 4 mA steps), +1V2_VCCA (50 mohm: 0.8 mA) */
    CHECK_NEAR(rx_mv(RAILX_VBUS), 0, 8);
    CHECK_NEAR(rx_ma(RAILX_VBUS), 0, 1);
    CHECK_NEAR(rx_mv(RAILX_1V2), 1200, 8);
    CHECK_NEAR(rx_ma(RAILX_1V2), 600, 2);
    CHECK_NEAR(rx_mv(RAILX_VCCA), 1209, 8);
    CHECK_NEAR(rx_ma(RAILX_VCCA), 230, 1);
    /* U1310: +2V5 (50 mohm), +5V_BUCK (20 mohm: 2 mA), +3V3_DLY (50 mohm) */
    CHECK_NEAR(rx_mv(RAILX_2V5), 2535, 8);
    CHECK_NEAR(rx_ma(RAILX_2V5), 60, 1);
    CHECK_NEAR(rx_mv(RAILX_5V_BUCK), 5020, 8);
    CHECK_NEAR(rx_ma(RAILX_5V_BUCK), sim_i5_ma(), 1);
    CHECK_NEAR(rx_mv(RAILX_3V3_DLY), 3300, 8);
    CHECK_NEAR(rx_ma(RAILX_3V3_DLY), 166, 1);
    /* the INA226s on +2V5_SMP (0x45, 50 mohm: 0.05 mA steps) and +5V_HEAT (0x46, 20 mohm: 0.125 mA; heaters off: 0) */
    CHECK_NEAR(rx_mv(RAILX_2V5_SMP), 2510, 2);
    CHECK_NEAR(rx_ma(RAILX_2V5_SMP), 450, 1);
    CHECK_NEAR(rx_mv(RAILX_5V_HEAT), 5000, 2);
    CHECK_NEAR(rx_ma(RAILX_5V_HEAT), 0, 1);
    CHECK_NEAR(s16(REG_HEAT_PWR_MW), 0, 1);
    /* U411, remapped: ch1 the whole +5V (20 mohm), ch2 the whole +3V3 (10 mohm), ch3 +2V8_GNSS */
    CHECK_NEAR(pod_reg16(REG_RAIL + 0), 5000, 8);
    CHECK_NEAR(s16(REG_RAIL_MA + 0), 1600, 2);
    CHECK_NEAR(pod_reg16(REG_RAIL + 8), 3300, 8);
    CHECK_NEAR(s16(REG_RAIL_MA + 8), 1500, 2);
    /* every value moves with its rail (one more cycle) */
    run_cycles(1);
    env.v1v2_mv = 1180; env.i1v2_ma = 900; env.vcca_mv = 1190; env.ivcca_ma = 300; env.v2v5aux_mv = 2480;
    env.i2v5aux_ma = 90; env.vdly_mv = 3280; env.idly_ma = 190; env.v5buck_mv = 4990; env.vin_mv = 22200;
    env.i3v3_ma = 2100; env.v2v5smp_mv = 2490; env.ismp_ma = 520; env.v5heat_mv = 4900;
    run_cycles(1);
    CHECK_NEAR(rx_mv(RAILX_2V5_SMP), 2490, 2);
    CHECK_NEAR(rx_ma(RAILX_2V5_SMP), 520, 1);
    CHECK_NEAR(rx_mv(RAILX_5V_HEAT), 4900, 2);
    CHECK_NEAR(rx_mv(RAILX_1V2), 1180, 8);
    CHECK_NEAR(rx_ma(RAILX_1V2), 900, 2);
    CHECK_NEAR(rx_mv(RAILX_VCCA), 1190, 8);
    CHECK_NEAR(rx_ma(RAILX_VCCA), 300, 1);
    CHECK_NEAR(rx_mv(RAILX_2V5), 2480, 8);
    CHECK_NEAR(rx_ma(RAILX_2V5), 90, 1);
    CHECK_NEAR(rx_mv(RAILX_3V3_DLY), 3280, 8);
    CHECK_NEAR(rx_ma(RAILX_3V3_DLY), 190, 1);
    CHECK_NEAR(rx_mv(RAILX_5V_BUCK), 4990, 8);
    CHECK_NEAR(rx_mv(RAILX_VIN), 22200, 2);
    CHECK_NEAR(rx_ma(RAILX_VIN), sim_vin_ma(), 1);
    CHECK_NEAR(s16(REG_RAIL_MA + 8), 2100, 2);
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
    /* on USB alone: VBUS carries +5V's current, the drone's channels read nothing and are not checked */
    env.vin_mv = 0;
    env.vbus_mv = 5040;
    env.cc_mv[0] = 1680;
    sim_run_ms(3 * CYCLE);
    CHECK_NEAR(rx_mv(RAILX_VBUS), 5040, 8);
    CHECK_NEAR(rx_ma(RAILX_VBUS), sim_vbus_ma(), 1);
    CHECK_NEAR(rx_ma(RAILX_VBUS), 1600, 1);
    CHECK_NEAR(rx_mv(RAILX_VIN), 0, 2);
    CHECK_NEAR(rx_mv(RAILX_5V_BUCK), 0, 8);
    CHECK_NEAR(rx_ma(RAILX_5V_BUCK), 0, 1);
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);               /* +5V_BUCK at 0 V is no fault on USB */
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_RAIL_BAD, 0);
    CHECK_NEAR(pod_reg16(REG_POWER_IN_MW), 5040 * 1600 / 1000, 10);   /* the input power is USB's now */
    CHECK_EQ(sim_i2c2_overlaps, 0);
}

/* one rail's limits: in just inside each end, out just outside (readings in the chip's steps: 8 mV for the INA3221,
 * 1.25 mV for the INA226) */
typedef struct { const char *name; double *v; int rail; double good, in_lo, out_lo, in_hi, out_hi; int usb; } lim_t;

static void t_new_limits(void)
{
    const lim_t L[] = {
        { "+1V2", &env.v1v2_mv, MRAIL_1V2, 1200, 1144, 1132, 1256, 1268, 0 },
        { "+1V2_VCCA", &env.vcca_mv, MRAIL_VCCA, 1209, 1168, 1160, 1232, 1240, 0 },
        { "+2V5", &env.v2v5aux_mv, MRAIL_2V5, 2535, 2384, 2368, 2616, 2632, 0 },
        { "+3V3_DLY", &env.vdly_mv, MRAIL_3V3_DLY, 3300, 3144, 3128, 3456, 3472, 0 },
        { "+5V_BUCK", &env.v5buck_mv, MRAIL_5V_BUCK, 5020, 4760, 4744, 5248, 5256, 0 },
        { "VBUS", &env.vbus_mv, MRAIL_VBUS, 5000, 4368, 4352, 5496, 5504, 1 },
        { "VIN", &env.vin_mv, MRAIL_VIN, 12000, 6100, -1, 25990, 26010, 0 },
        { "+5V", &env.v5_mv, MRAIL_5V, 5000, 4104, 4088, 5496, 5504, 0 },
        { "+2V5_SMP", &env.v2v5smp_mv, MRAIL_2V5_SMP, 2510, 2376, 2374, 2624, 2626, 0 },
        { "+5V_HEAT", &env.v5heat_mv, MRAIL_5V_HEAT, 5000, 4101, 4099, 5499, 5501, 0 },
    };
    for (unsigned i = 0; i < sizeof L / sizeof L[0]; i++) {
        const lim_t *l = &L[i];
        boot_settled();
        if (l->usb) {                                   /* VBUS is checked only with a source attached */
            env.cc_mv[0] = 1680;
            env.vbus_mv = 5000;
        }
        sim_run_ms(3 * CYCLE);
        pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
        sim_run_ms(2);
        CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
        const double pts[4] = { l->in_lo, l->out_lo, l->in_hi, l->out_hi };
        for (int p = 0; p < 4; p++) {
            if (pts[p] < 0)
                continue;                               /* VIN below 6.0 V is not the drone: never checked */
            *l->v = pts[p];
            sim_run_ms(3 * CYCLE);
            int bad = p & 1;
            uint16_t rb = pod_reg16(REG_RAIL_BAD);
            if (((rb >> l->rail) & 1) != bad)
                fprintf(stderr, "    %s at %.0f mV: RAIL_BAD %04x\n", l->name, pts[p], rb);
            CHECK_EQ((rb >> l->rail) & 1, bad);
            CHECK_EQ((pod_reg16(REG_STATUS) & ST_RAIL_BAD) != 0, bad || (l->rail == MRAIL_5V && (rb & RB_ADC)));
            if (bad) {
                CHECK(pod_reg16(REG_ALERT_LATCH) & ST_RAIL_BAD);
                CHECK_EQ(sim_alert_n(), 0);
            }
        }
        /* back to normal: the bit clears after two cycles, the latch holds until the host clears it */
        *l->v = l->good;
        sim_run_ms(3 * CYCLE);
        CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
        CHECK(pod_reg16(REG_ALERT_LATCH) & ST_RAIL_BAD);
        pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
        sim_run_ms(2);
        CHECK_EQ(sim_alert_n(), 1);
    }
    /* one bad cycle is tolerated */
    boot_settled();
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    env.vcca_mv = 1100;
    sim_run_ms(CYCLE);
    env.vcca_mv = 1209;
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_RAIL_BAD, 0);
    /* the conditional ones: +5V_BUCK and VIN are not checked on USB, VBUS not without a source attached */
    boot_settled();
    env.vbus_mv = 3000;                                 /* no CC: nothing attached, VBUS not checked */
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
    env.vin_mv = 0;
    env.vbus_mv = 5000;
    env.cc_mv[0] = 1680;
    env.v5buck_mv = 3000;
    sim_run_ms(3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);
    /* RAIL_BAD's other bits: +2V8_GNSS (12) and the ADC (15) */
    boot_settled();
    gnss(2500, 37);
    sim_run_ms(3 * CYCLE);
    CHECK(pod_reg16(REG_RAIL_BAD) & RB_GNSS);
    gnss(0, 0);
    env.v2v5_mv = 2300;                                 /* +2V5_CML: the ADC's check and U410's */
    sim_run_ms(3 * CYCLE);
    CHECK(pod_reg16(REG_RAIL_BAD) & RB_ADC);
    CHECK(pod_reg16(REG_RAIL_BAD) & RB_RAIL(MRAIL_2V5_CML));
}

static void t_new_chips_missing(void)
{
    /* the INA226's Die ID may read 2260h or 2261h (its country of origin): both are it */
    sim_reset();
    env.ina226_die = 0x2261;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK(monitor_ok(MON_U1302));
    CHECK_NEAR(rx_mv(RAILX_VIN), 12000, 2);
    /* something else at 0x44 (a die ID that is not 226xh): failed, withheld, FAULTS2[2], STATUS[14], the latch */
    sim_reset();
    env.ina226_die = 0x2270;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK_EQ(monitor_ok(MON_U1302), 0);
    CHECK_EQ(pod_reg16(REG_FAULTS2), FAULT2_U1302);
    CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_MON_FAULT);
    CHECK_EQ(pod_reg16(REG_RAILX_MV + 2 * RAILX_VIN), MON_NA);
    CHECK_EQ(pod_reg16(REG_RAILX_MA + 2 * RAILX_VIN), MON_NA);
    CHECK_EQ(pod_reg16(REG_POWER_IN_MW), 0);            /* USB's (U1309 answers): nothing on VBUS */
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_MONS, 0);
    /* U1309 not answering: its three rails 8000h, FAULTS2[0]; the others unaffected */
    sim_reset();
    env.mon_nak[MON_U1309] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_FAULTS2), FAULT2_U1309);
    for (int k = RAILX_VBUS; k <= RAILX_VCCA; k++) {
        CHECK_EQ(pod_reg16((uint16_t)(REG_RAILX_MV + 2 * k)), MON_NA);
        CHECK_EQ(pod_reg16((uint16_t)(REG_RAILX_MA + 2 * k)), MON_NA);
    }
    CHECK_NEAR(rx_mv(RAILX_2V5), 2535, 8);
    CHECK_NEAR(pod_reg16(REG_POWER_IN_MW), env.vin_mv * sim_vin_ma() / 1000.0, 300);  /* (the heaters ramp meanwhile) */
    CHECK_EQ(pod_reg16(REG_RAIL_BAD), 0);               /* unknown is not out of range */
    /* it answers again: eight good cycles clear it */
    env.mon_nak[MON_U1309] = 0;
    sim_run_ms(10 * CYCLE);
    CHECK_EQ(pod_reg16(REG_FAULTS2), 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_MON_FAULT, 0);
    CHECK_NEAR(rx_mv(RAILX_1V2), 1200, 8);
    /* U1310 with a wrong ID: FAULTS2[1], its rails withheld */
    sim_reset();
    env.mon_wrong_id[MON_U1310] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3 * CYCLE);
    CHECK_EQ(pod_reg16(REG_FAULTS2), FAULT2_U1310);
    for (int k = RAILX_2V5; k <= RAILX_3V3_DLY; k++)
        CHECK_EQ(pod_reg16((uint16_t)(REG_RAILX_MV + 2 * k)), MON_NA);
    /* the heaters' INA226 (0x46) missing: FAULTS2[4], +5V_HEAT and HEAT_PWR_MW 8000h; the heaters still run, their
     * mW-to-mA from +5V (the ADC's) instead.  +2V5_SMP's (0x45) with a wrong ID: FAULTS2[3] */
    sim_reset();
    env.mon_nak[MON_U1312] = 1;
    env.mon_wrong_id[MON_U1420] = 1;
    app_init();
    sim_run_ms(SIM_BOOT_MS + 3000);
    CHECK_EQ(pod_reg16(REG_FAULTS2), FAULT2_U1312 | FAULT2_U1420);
    CHECK_EQ(pod_reg16(REG_RAILX_MV + 2 * RAILX_5V_HEAT), MON_NA);
    CHECK_EQ(pod_reg16(REG_RAILX_MA + 2 * RAILX_2V5_SMP), MON_NA);
    CHECK_EQ(pod_reg16(REG_HEAT_PWR_MW), MON_NA);
    CHECK(sim_pwm(0) > 0);
    CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_HEATER_FAULT, 0);
    /* the INA226 back at its reset configuration: seen and rewritten (4527h) */
    boot_settled();
    sim_ina_power_cycle(MON_U1302);
    CHECK_EQ(sim_ina_config(MON_U1302), 0x4127);
    sim_run_ms(CYCLE + 50);
    CHECK_EQ(monitor_ina_config_seen(MON_U1302), 0x4127);
    CHECK_EQ(sim_ina_config(MON_U1302), MON_INA226_CONFIG);
    CHECK_EQ(pod_reg16(REG_FAULTS2), 0);
}

/* i2c_clear.h (2026-12-24): a part cut off in the middle of a transfer, by a reset of the pMCU alone.  It is at bit `bit`
 * of a byte it sends (9 = the master's acknowledge), or it holds the acknowledge of a byte it was sent.  It moves SDA when
 * SCL falls, takes the acknowledge when SCL rises, and only a START, a STOP or a missing acknowledge ends its transfer. */
static struct {
    int scl, sda, bit, sending, idle, clocks, dead;
    uint8_t byte;
} stuck;

static int stuck_holds(void)
{
    if (stuck.dead)
        return 1;
    if (stuck.idle)
        return 0;
    return stuck.sending ? stuck.bit < 9 && !((stuck.byte >> (8 - stuck.bit)) & 1) : stuck.bit == 9;
}
static int stuck_line(void) { return stuck.sda && !stuck_holds(); }
static void stuck_scl(int v)
{
    if (stuck.scl && !v) {                              /* falling: the next bit */
        if (++stuck.bit > 9)
            stuck.bit = 1;
        stuck.clocks++;
    } else if (!stuck.scl && v && stuck.sending && stuck.bit == 9 && stuck_line()) {
        stuck.idle = 1;                                 /* no acknowledge: it stops sending */
    }
    stuck.scl = v;
}
static void stuck_sda(int v)
{
    int was = stuck_line();
    stuck.sda = v;
    if (stuck.scl && was != stuck_line() && !stuck.dead)
        stuck.idle = 1;                                 /* START or STOP: every part listens for an address again */
}
static void stuck_wait(void) { }
static const i2c_lines_t stuck_io = { stuck_scl, stuck_sda, stuck_line, stuck_wait };

static void t_bus_cleared(void)
{
    for (int byte = 0; byte < 256; byte++)
        for (int bit = 1; bit <= 9; bit++)
            for (int sending = 0; sending < 2; sending++) {
                memset(&stuck, 0, sizeof stuck);
                stuck.scl = stuck.sda = 1;
                stuck.byte = (uint8_t)byte;
                stuck.bit = bit;
                stuck.sending = sending;
                int held = !stuck_line();
                CHECK_EQ(i2c_clear(&stuck_io), 1);
                CHECK_EQ(stuck_line(), 1);              /* the bus is free */
                CHECK(stuck.clocks <= 9);
                CHECK(held ? stuck.idle : !stuck.clocks);       /* idle again; a free bus is not touched */
                CHECK(stuck.scl && stuck.sda);
            }
    memset(&stuck, 0, sizeof stuck);
    stuck.scl = stuck.sda = 1;
    stuck.dead = 1;                                     /* a short: said, and it ends */
    CHECK_EQ(i2c_clear(&stuck_io), 0);
    CHECK(stuck.clocks <= 9 && stuck.scl && stuck.sda);
}

TESTS(monitor_tests) = {
    T(t_bus_cleared),
    T(t_devices_and_readings), T(t_limits), T(t_missing_and_wrong), T(t_ina_reconfigured), T(t_bus_shared),
    T(t_new_channels), T(t_new_limits), T(t_new_chips_missing), { 0, 0 },
};
