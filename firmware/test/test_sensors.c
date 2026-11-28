/* test_sensors.c - the telemetry additions (src/sensors.c) against test/sim_sensors.c's models, through the host's I2C at
 * 0x4200: the slow ADC (both parts), Vtune and the detectors and their alarms, the extra TMP1075s, the BME68x (its
 * integer compensation against the data sheet's floating-point one; the gas heater never run), the LSM6DSO (scaling,
 * its configuration restored after a reset, the vibration RMS), missing and wrong chips, and the bus shared.  The same
 * file on both boards: the expectations come from sensors_config.h. */
#include <math.h>
#include <stdio.h>
#include "t.h"
#include "sim.h"
#include "sim_sensors.h"
#include "app.h"
#include "config.h"
#include "regs.h"
#include "sensors.h"
#include "monitor.h"
#include "tmp117.h"

static uint16_t sr(uint16_t off) { return pod_reg16((uint16_t)(SENS_SUB_BASE - 0x4000 + off)); }
static int16_t ss(uint16_t off) { return (int16_t)sr(off); }
static uint32_t sr32(uint16_t off) { return pod_reg32((uint16_t)(SENS_SUB_BASE - 0x4000 + off)); }

static void run_cycles(int n)
{
    uint32_t c0 = sensors_cycles();
    for (int t = 0; t < n * (SENS_PERIOD_MS + 200) && sensors_cycles() - c0 < (uint32_t)n; t++)
        sim_run_ms(1);
    sim_run_ms(2);
}

static void boot(void)
{
    sim_boot();
    SIM_BOARD_UP();
    sim_run_ms(400);
    run_cycles(2);
}

static void t_readings(void)
{
    boot();
    CHECK_EQ(sr(SENS_FAULTS), 0);
    CHECK_EQ(sr(SENS_ALARM), 0);
    CHECK_EQ(sr(SENS_INFO) & 3, SENS_ADC_PART);
    CHECK((sr(SENS_INFO) >> 2) & 1);                    /* a BME688 */
    CHECK_EQ(sr(SENS_INFO) >> 8, SENS_TMPX_N);
    /* every channel read, 12 bits of +3V3 (0.81 mV); channels outside the mask read 8000h; the board's own channel
     * (DroneChirp-ECP5: ADC_MV[3], FTUNE from the pMCU's PA6 since 2026-11-27) its own reading */
    for (int ch = 0; ch < 8; ch++) {
#ifdef SENS_ADC_CH_EXT
        if (ch == SENS_ADC_CH_EXT) {
            CHECK_NEAR(ss((uint16_t)(SENS_ADC_MV + 2 * ch)), env.ftune_mv, 2);
            continue;
        }
#endif
        if ((SENS_ADC_CH_MASK >> ch) & 1)
            CHECK_NEAR(ss((uint16_t)(SENS_ADC_MV + 2 * ch)), senv.adc_mv[ch], 1.0);
        else
            CHECK_EQ(sr((uint16_t)(SENS_ADC_MV + 2 * ch)), 0x8000);
    }
    CHECK_NEAR(ss(SENS_VTUNE_MV), 1500, 1);
    /* the detectors: VRMS / 36.5 mV/dB - 35.2 dBm */
    CHECK_NEAR(ss(SENS_DET_REF_CDBM), (628.0 / 36.5 - 35.2) * 100.0, 4);
    CHECK_NEAR(ss(SENS_DET_CLK_CDBM), (701.0 / 36.5 - 35.2) * 100.0, 4);
    /* the extra TMP1075s, and never their 0 C before the first conversion */
    for (int k = 0; k < SENS_TMPX_N; k++)
        CHECK_NEAR(ss((uint16_t)(SENS_TEMPX2 + 2 * k)), senv.tmpx_c[k] * 100.0, 7);
    for (int k = SENS_TMPX_N; k < 8; k++)
        CHECK_EQ(sr((uint16_t)(SENS_TEMPX2 + 2 * k)), 0x8000);
    /* the BME688: the firmware's integer compensation against the data sheet's floating-point one */
    CHECK_NEAR(ss(SENS_ENV_T), 2150, 5);
    CHECK_NEAR(sr(SENS_ENV_RH), 4500, 30);
    CHECK_NEAR((double)sr32(SENS_ENV_P), 95000.0, 10.0);
    CHECK(sim_env_measurements >= 2);
    /* its gas heater: told to stay off, and never run */
    CHECK_EQ(sim_env_heat_off, 1);
    CHECK_EQ(sim_env_heat_writes, 0);
    /* the IMU: 1 g on Z, nothing else; 31 C */
    CHECK_NEAR(ss(SENS_ACC_MG + 0), 0, 1);
    CHECK_NEAR(ss(SENS_ACC_MG + 2), 0, 1);
    CHECK_NEAR(ss(SENS_ACC_MG + 4), 1000, 1);
    for (int a = 0; a < 3; a++)
        CHECK_NEAR(ss((uint16_t)(SENS_GYRO_DDPS + 2 * a)), 0, 1);
    CHECK_NEAR(ss(SENS_IMU_T), 3100, 1);
    CHECK(sr(SENS_VIB_RMS) <= 1);
    CHECK_NEAR(sr(SENS_IMU_SAMPLES), 1000 / SENS_IMU_PERIOD_MS, 3);
    /* each value follows its input */
    for (int ch = 0; ch < 8; ch++)
        senv.adc_mv[ch] = 3000.0 - 300.0 * ch;
    for (int k = 0; k < 8; k++)
        senv.tmpx_c[k] = -10.0 + 7.0 * k;
    senv.env_t_c = -12.25;
    senv.env_rh = 87.5;
    senv.env_p_pa = 61640.0;                            /* about 4 km */
    senv.acc_mg[0] = -250.0; senv.acc_mg[1] = 3999.0; senv.acc_mg[2] = -7800.0;
    senv.gyro_dps[0] = 123.4; senv.gyro_dps[1] = -987.6; senv.gyro_dps[2] = 0.5;
    senv.imu_t_c = -5.5;
#ifdef SENS_ADC_CH_EXT
    env.ftune_mv = 1234.0;                              /* the FTUNE node moved (the DNP PWM fitted, say) */
#endif
    run_cycles(2);
    for (int ch = 0; ch < 8; ch++)
        if ((SENS_ADC_CH_MASK >> ch) & 1)
            CHECK_NEAR(ss((uint16_t)(SENS_ADC_MV + 2 * ch)), senv.adc_mv[ch], 1.0);
#ifdef SENS_ADC_CH_EXT
    CHECK_NEAR(ss((uint16_t)(SENS_ADC_MV + 2 * SENS_ADC_CH_EXT)), 1234.0, 2);   /* not U1407's AIN3 (unconnected) */
#endif
    for (int k = 0; k < SENS_TMPX_N; k++)
        CHECK_NEAR(ss((uint16_t)(SENS_TEMPX2 + 2 * k)), senv.tmpx_c[k] * 100.0, 7);
    CHECK_NEAR(ss(SENS_ENV_T), -1225, 5);
    CHECK_NEAR(sr(SENS_ENV_RH), 8750, 30);
    CHECK_NEAR((double)sr32(SENS_ENV_P), 61640.0, 10.0);
    CHECK_NEAR(ss(SENS_ACC_MG + 0), -250, 1);
    CHECK_NEAR(ss(SENS_ACC_MG + 2), 3999, 1);
    CHECK_NEAR(ss(SENS_ACC_MG + 4), -7800, 1);
    CHECK_NEAR(ss(SENS_GYRO_DDPS + 0), 1234, 1);
    CHECK_NEAR(ss(SENS_GYRO_DDPS + 2), -9876, 1);
    CHECK_NEAR(ss(SENS_GYRO_DDPS + 4), 5, 1);
    CHECK_NEAR(ss(SENS_IMU_T), -550, 1);
    CHECK_EQ(sim_i2c2_overlaps, 0);
    printf("    the BME688 at -12.25 C, 87.5 %%, 61640 Pa reads %d, %u, %u\n", ss(SENS_ENV_T), sr(SENS_ENV_RH),
           (unsigned)sr32(SENS_ENV_P));
}

static void t_both_adcs(void)
{
    /* the other part of the family: the same readings, told apart by register 20h */
    for (int part = 0; part < 2; part++) {
        sim_reset();
        senv.adc_ads7128 = part;
        app_init();
        SIM_BOARD_UP();
        sim_run_ms(400);
        run_cycles(2);
        CHECK_EQ(sr(SENS_INFO) & 3, part ? SENS_ADC_ADS7128 : SENS_ADC_TLA2528);
        CHECK_NEAR(ss(SENS_VTUNE_MV), 1500, 1);
        CHECK_EQ(sr(SENS_FAULTS) & SF_ADC, 0);
    }
    /* a reset of the ADC (its BOR set) changes nothing: manual mode is its reset state; BOR is cleared */
    boot();
    sim_adc_power_cycle();
    senv.adc_mv[SENS_ADC_CH_VTUNE] = 2000.0;
    run_cycles(2);
    CHECK_NEAR(ss(SENS_VTUNE_MV), 2000, 1);
    CHECK_EQ(sr(SENS_FAULTS), 0);
}

static void t_vtune_alarm(void)
{
    /* Vtune outside 0.4-2.8 V: SENS_ALARM[0] after two readings, the STATUS bit, the latch, ALERT_N */
    static const struct { double mv; int bad; } v[] = {
        { 401, 0 }, { 399, 1 }, { 1500, 0 }, { 2799, 0 }, { 2801, 1 }, { 100, 1 }, { 3290, 1 }, { 1500, 0 },
    };
    boot();
    pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
    sim_run_ms(2);
    for (unsigned i = 0; i < sizeof v / sizeof v[0]; i++) {
        senv.adc_mv[SENS_ADC_CH_VTUNE] = v[i].mv;
        run_cycles(1);
        CHECK_EQ(sr(SENS_ALARM) & SA_VTUNE, 0);         /* one reading: not yet ... */
        run_cycles(1);
        CHECK_EQ((sr(SENS_ALARM) & SA_VTUNE) != 0, v[i].bad);   /* ... two: settled */
        CHECK_EQ((pod_reg16(REG_STATUS) & ST_SENS_ALARM) != 0, v[i].bad);
        if (v[i].bad) {
            CHECK(pod_reg16(REG_ALERT_LATCH) & ST_SENS_ALARM);
            CHECK_EQ(sim_alert_n(), 0);
        }
        /* recovery needs two good readings, then the host clears the latch */
        senv.adc_mv[SENS_ADC_CH_VTUNE] = 1500;
        run_cycles(2);
        CHECK_EQ(sr(SENS_ALARM), 0);
        pod_wreg16(REG_ALERT_LATCH, 0xFFFF);
        sim_run_ms(2);
        CHECK_EQ(sim_alert_n(), 1);
    }
    /* CONTROL[11] off: STATUS[2] says so, but the alert latch does not take it (no alert) */
    pod_wreg16(REG_CONTROL, CONTROL_DEFAULT & ~CTL_ALERT_SENS);
    senv.adc_mv[SENS_ADC_CH_VTUNE] = 200;
    run_cycles(3);
    CHECK(pod_reg16(REG_STATUS) & ST_SENS_ALARM);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_SENS_ALARM, 0);
    CHECK_EQ(sim_alert_n(), 1);
}

static void t_detector_alarms(void)
{
    boot();
    /* the reference gone (below -30 dBm at the detector) and the clock too hot (above +15 dBm) */
    senv.adc_mv[SENS_ADC_CH_DET_REF] = 150.0;            /* -31.1 dBm */
    senv.adc_mv[SENS_ADC_CH_DET_CLK] = 1850.0;           /* +15.5 dBm */
    run_cycles(3);
    CHECK_EQ(sr(SENS_ALARM), SA_DET_REF | SA_DET_CLK);
    CHECK(pod_reg16(REG_STATUS) & ST_SENS_ALARM);
    /* a CAL intercept moves the reading and the window with it */
    senv.adc_mv[SENS_ADC_CH_DET_REF] = 628.0;
    senv.adc_mv[SENS_ADC_CH_DET_CLK] = 628.0;
    pod_wreg16(REG_CAL + SENS_CAL_DET_INTERCEPT(1), (uint16_t)(int16_t)-3000);
    run_cycles(3);
    CHECK_NEAR(ss(SENS_DET_REF_CDBM), (628.0 / 36.5 - 35.2) * 100.0, 4);
    CHECK_NEAR(ss(SENS_DET_CLK_CDBM), (628.0 / 36.5 - 30.0) * 100.0, 4);
    CHECK_EQ(sr(SENS_ALARM), 0);
}

static void t_vibration(void)
{
    /* 100 mg of vibration on each axis at 137 Hz (sampled at 50 Hz: aliased, its power kept): about 70.7 mg RMS an
     * axis, 122 mg together; the 1 g of gravity is the mean, not vibration */
    boot();
    senv.vib_mg = 100.0;
    senv.vib_hz = 137.0;
    double sum_v = 0, sum_a = 0;
    int n = 0;
    for (int w = 0; w < 6; w++) {
        sim_run_ms(SENS_VIB_WINDOW_MS);
        if (w < 1)
            continue;                                   /* the first window straddles the start */
        sum_v += sr(SENS_VIB_RMS);
        for (int a = 0; a < 3; a++)
            sum_a += sr((uint16_t)(SENS_VIB_AXIS + 2 * a));
        n++;
        CHECK_NEAR(sr(SENS_IMU_SAMPLES), 1000 / SENS_IMU_PERIOD_MS, 3);
    }
    double mv = sum_v / n, ma = sum_a / (3 * n);
    printf("    100 mg at 137 Hz: VIB_RMS %.1f mg (expected 122.5), an axis %.1f mg (70.7)\n", mv, ma);
    CHECK_NEAR(mv, 100.0 * sqrt(1.5), 100.0 * sqrt(1.5) * 0.15);
    CHECK_NEAR(ma, 100.0 / sqrt(2.0), 100.0 / sqrt(2.0) * 0.15);
    /* and 10 mg at 61 Hz */
    senv.vib_mg = 10.0;
    senv.vib_hz = 61.0;
    sim_run_ms(2 * SENS_VIB_WINDOW_MS);
    CHECK_NEAR(sr(SENS_VIB_RMS), 10.0 * sqrt(1.5), 3);
    /* none */
    senv.vib_mg = 0.0;
    sim_run_ms(2 * SENS_VIB_WINDOW_MS);
    CHECK(sr(SENS_VIB_RMS) <= 1);
}

static void t_imu_reset(void)
{
    /* the IMU power-cycled (its control registers back to 00h: powered down, +-2 g): found within a window,
     * rewritten, and its readings right again */
    boot();
    senv.acc_mg[2] = 1000.0;
    sim_imu_power_cycle();
    sim_run_ms(3 * SENS_VIB_WINDOW_MS);
    CHECK_NEAR(ss(SENS_ACC_MG + 4), 1000, 1);
    CHECK_EQ(sr(SENS_FAULTS) & SF_IMU, 0);
}

static void t_missing(void)
{
    /* each chip missing or wrong in turn: its SENS_FAULTS bit after three tries, its readings 8000h, STATUS[14] and
     * the latch; the others unaffected; back, it clears after eight good ones */
    for (int d = 0; d < SIM_S_TMPX0 + SENS_TMPX_N; d++) {
        for (int how = 0; how < 2; how++) {
            sim_reset();
            if (how)
                senv.wrong_id[d] = 1;
            else
                senv.nak[d] = 1;
            app_init();
            sim_run_ms(400);
            run_cycles(4);
            uint16_t want = d == SIM_S_ADC ? SF_ADC : d == SIM_S_ENV ? SF_ENV : d == SIM_S_IMU ? SF_IMU
                          : (uint16_t)SF_TMPX(d - SIM_S_TMPX0);
            CHECK_EQ(sr(SENS_FAULTS), want);
            CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);
            CHECK(pod_reg16(REG_ALERT_LATCH) & ST_MON_FAULT);
            if (d == SIM_S_ADC) {
                CHECK_EQ(sr(SENS_VTUNE_MV), 0x8000);
                CHECK_EQ(sr(SENS_ADC_MV), 0x8000);
                CHECK_EQ(sr(SENS_ALARM), 0);             /* unknown is no alarm */
            }
            if (d == SIM_S_ENV) {
                CHECK_EQ(sr(SENS_ENV_T), 0x8000);
                CHECK_EQ(sr32(SENS_ENV_P), 0x80000000u);
            }
            if (d == SIM_S_IMU) {
                CHECK_EQ(sr(SENS_ACC_MG), 0x8000);
                CHECK_EQ(sr(SENS_VIB_RMS), 0x8000);
            }
            if (d >= SIM_S_TMPX0)
                CHECK_EQ(sr((uint16_t)(SENS_TEMPX2 + 2 * (d - SIM_S_TMPX0))), 0x8000);
            if (d != SIM_S_ADC)
                CHECK_NEAR(ss(SENS_VTUNE_MV), 1500, 1);
            senv.nak[d] = senv.wrong_id[d] = 0;
            run_cycles(10);
            CHECK_EQ(sr(SENS_FAULTS), 0);
            CHECK_EQ(pod_reg16(REG_STATUS) & ST_MON_FAULT, 0);
        }
    }
    /* a BME68x whose measurement never completes: its last values kept for two cycles, then failed */
    boot();
    senv.env_never_ready = 1;
    run_cycles(1);
    CHECK_NEAR(ss(SENS_ENV_T), 2150, 5);
    run_cycles(4);
    CHECK(sr(SENS_FAULTS) & SF_ENV);
    /* a BME680 (variant 00h) is taken too */
    sim_reset();
    senv.env_variant = 0;
    app_init();
    sim_run_ms(400);
    run_cycles(2);
    CHECK_EQ((sr(SENS_INFO) >> 2) & 1, 0);
    CHECK_NEAR(ss(SENS_ENV_T), 2150, 5);
}

static void t_bus_shared(void)
{
    /* with the IMU at 50 Hz and the slow cycle on the same bus, the TMP117s and the telemetry keep their rates and no
     * transaction overlaps another */
    boot();
    uint32_t t0 = tmp117_cycles(), m0 = monitor_cycles(), s0 = sensors_cycles(), i0 = sim_imu_reads;
    sim_run_ms(10000);
    CHECK_NEAR(tmp117_cycles() - t0, 10000 / TMP117_PERIOD_MS, 2);
    CHECK_NEAR(monitor_cycles() - m0, 10000 / MON_PERIOD_MS, 2);
    CHECK_NEAR(sensors_cycles() - s0, 10000 / SENS_PERIOD_MS, 1);
    CHECK_NEAR(sim_imu_reads - i0, 10000 / SENS_IMU_PERIOD_MS, 25);
    CHECK_EQ(sim_i2c2_overlaps, 0);
    for (int k = 0; k < MON_NDEV; k++)
        CHECK(monitor_ok(k));
    CHECK_EQ(sr(SENS_FAULTS), 0);
    CHECK(sim_watchdog_max_gap_ms <= 3);
    CHECK(sim_max_poll_us < 2000);
    printf("    10 s: %u TMP117 cycles, %u telemetry, %u sensor cycles, %u IMU reads\n",
           (unsigned)(tmp117_cycles() - t0), (unsigned)(monitor_cycles() - m0), (unsigned)(sensors_cycles() - s0),
           (unsigned)(sim_imu_reads - i0));
    /* the block is read-only */
    uint8_t junk[2] = { 0x55, 0xAA };
    uint16_t v0 = sr(SENS_VTUNE_MV);
    pod_write((uint16_t)(SENS_SUB_BASE + SENS_VTUNE_MV), junk, 2);
    sim_run_ms(2);
    CHECK_EQ(sr(SENS_VTUNE_MV), v0);
}

TESTS(sensors_tests) = {
    T(t_readings), T(t_both_adcs), T(t_vtune_alarm), T(t_detector_alarms), T(t_vibration), T(t_imu_reset), T(t_missing),
    T(t_bus_shared), { 0, 0 },
};
