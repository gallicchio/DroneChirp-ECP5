/* test_adc16.c - the 16-bit converters (src/adc16.c, hooked into src/sensors.c) against test/sim_adc16.c's ADS112C04
 * model, through the host's I2C at 0x4300: every channel's scaling, the calibration, a converter missing, wrong or
 * reset, a conversion lost to a bad CRC, to a register that landed wrong and to a conversion that never ends, the
 * alarm window, the range's ends, the bus shared with the other schedules, and (netlist rp14) the thermistors with
 * their ranging gain and the two converters apart.  The expectations come from sensors_config.h's table. */
#include <math.h>
#include <stdio.h>
#include "t.h"
#include "sim.h"
#include "sim_sensors.h"
#include "sim_adc16.h"
#include "app.h"
#include "config.h"
#include "regs.h"
#include "sensors.h"
#include "adc16.h"
#ifdef SENS_ADC16 /* the whole file: a board without the converters (the pod's RC2.1) has no tests here */

#define A16_OFF (ADC16_SUB_BASE - 0x4000)
static uint16_t ar(uint16_t off) { return pod_reg16((uint16_t)(A16_OFF + off)); }
static int32_t ar32(uint16_t off) { return (int32_t)pod_reg32((uint16_t)(A16_OFF + off)); }
static uint8_t ar8(uint16_t off) { return (uint8_t)(pod_reg16((uint16_t)(A16_OFF + (off & ~1))) >> (8 * (off & 1))); }
static uint16_t sr(uint16_t off) { return pod_reg16((uint16_t)(SENS_SUB_BASE - 0x4000 + off)); }
#define ALL_CH ((uint16_t)((1u << ADC16_NCH) - 1))
#define NA32 ((int32_t)0x80000000)

static void run_scans(int n)
{
    uint32_t s0 = adc16_scans();
    /* (a scan that lost a conversion ends early, and the next still starts on its second) */
    for (int t = 0; t < (n + 1) * (ADC16_PERIOD_MS + 400) && adc16_scans() - s0 < (uint32_t)n; t++)
        sim_run_ms(1);
    sim_run_ms(2);
}

static void run_to_scan(uint32_t k)
{
    for (int t = 0; t < 20000 && adc16_scans() < k; t++)
        sim_run_ms(1);
    sim_run_ms(2);
}

static void boot(void)
{
    sim_boot();
    SIM_BOARD_UP();
    sim_run_ms(400);
    run_scans(2);
}

static double det_mdbm(double mv) { return (mv / 36.5 - 35.2) * 1000.0; }
#ifdef ADC16_PER_LANE
static double ntc_ohm(double t_c) { return 10000.0 * exp(3434.0 * (1.0 / (t_c + 273.15) - 1.0 / 298.15)); }
#endif

static void t_a16_readings(void)
{
    env.det_mv[0] = 628.0;
    boot();
    env.det_mv[0] = 628.0;                              /* -18.0 dBm at detector A */
    env.det_mv[1] = 591.5;                              /* -19.0 dBm at B */
    run_scans(8);                                       /* (rp14: a thermistor's gain climbs a step a scan) */
    CHECK_EQ(ar(A16_INFO), ADC16_N | (ADC16_NCH << 4) | (A16_LAYOUT << 12));
    CHECK_EQ(ar(A16_FAULTS), 0);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(ar(A16_OVER), 0);
    CHECK_EQ(ar(A16_ALARM), 0);
    CHECK_EQ(ar(A16_ERRORS), 0);                        /* none from the boot either: +3V3_RF's soft start is over */
    CHECK_EQ(sim_a16_illegal, 0);
    CHECK(sim_a16_pga_bypass_reads > 0);
    CHECK_EQ(sr(SENS_FAULTS), 0);
    CHECK_EQ(sr(SENS_ALARM), 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & (ST_MON_FAULT | ST_SENS_ALARM), 0);
    /* the detectors: a code is 62.5 uV, 0.0017 dB */
    CHECK_NEAR(ar32(LVL_DET_MDBM + 0), det_mdbm(628.0), 1.5);
    CHECK_NEAR(ar32(LVL_DET_MDBM + 4), det_mdbm(591.5), 1.5);
    CHECK_NEAR(ar32((uint16_t)(A16_UV + 4 * ADC16_CH_DET_A)), 628000, 32);
    CHECK_NEAR(ar32((uint16_t)(A16_UV + 4 * ADC16_CH_DET_B)), 591500, 32);
    CHECK_NEAR((int16_t)ar((uint16_t)(A16_CODE + 2 * ADC16_CH_DET_A)), 628.0 / 2048.0 * 32768.0, 0.6);
    CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_DET_A)), 0);            /* a level: gain 1, never ranging */
    /* the taps: each half its rail, so 125 uV of the rail a code */
    CHECK_NEAR(ar32(LVL_RAIL_UV + 0), 2531000, 65);
    CHECK_NEAR(ar32(LVL_RAIL_UV + 4), 2523000, 65);
    /* the converters' own thermometers (0.03125 C) and supplies (the / 4 monitor) */
    for (int d = 0; d < ADC16_N; d++) {
        CHECK_NEAR((int16_t)ar((uint16_t)(A16_TEMP_C100 + 2 * d)), senv.a16_temp_c[d] * 100.0, 2.1);
        CHECK_NEAR((int16_t)ar((uint16_t)(A16_AVDD_MV + 2 * d)), env.v3v3_rf_mv, 1.0);
    }
    for (int d = ADC16_N; d < ADC16_MAX_DEV; d++) {
        CHECK_EQ(ar((uint16_t)(A16_TEMP_C100 + 2 * d)), 0x8000);
        CHECK_EQ(ar((uint16_t)(A16_AVDD_MV + 2 * d)), 0x8000);
    }
#ifdef ADC16_PER_LANE
    /* the thermistors: 200 k x code / (64 x 32768), 0.095 ohm and 1.24 mK a code at 65 C */
    for (int k = 0; k < 2; k++) {
        CHECK_NEAR(ar32((uint16_t)(LVL_NTC_MC + 4 * k)), senv.ff_temp_c[k] * 1000.0, 3.0);
        CHECK_NEAR(ar32((uint16_t)(LVL_NTC_COHM + 4 * k)), ntc_ohm(senv.ff_temp_c[k]) * 100.0, 6.0);
    }
    CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_NTC_A)), 6);
    CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_NTC_B)), 6);
    CHECK_EQ(ar32((uint16_t)(A16_UV + 4 * ADC16_CH_NTC_A)), NA32);     /* a ratio, not a voltage */
    CHECK_EQ(ar32(LVL_RAIL_UV + 8), NA32);
#else
    /* tap A - tap B through the PGA at gain 8: 15.6 uV of the rail a code */
    CHECK_NEAR(ar32(LVL_RAIL_UV + 8), 8000, 9);
    CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_CML_DIFF)), 3);
    CHECK_EQ(ar32(LVL_NTC_MC), NA32);                   /* no thermistor on rp13 */
    CHECK_EQ(ar32(LVL_NTC_COHM), NA32);
#endif
    CHECK_EQ(ar32(LVL_DET_MDBM + 8), NA32);             /* slots no row fills */
    CHECK_EQ(ar32(LVL_RAIL_UV + 12), NA32);
    /* what the converter is for (review A4): a 0.005 dB step in the level is seen here, and is under a count of the
     * pMCU's own 12-bit reading of the same pin (0.022 dB a code, published in 0.01 dB) */
    int32_t before = ar32(LVL_DET_MDBM);
    int16_t before12 = (int16_t)pod_reg16(REG_DET_A);
    env.det_mv[0] += 0.005 * 36.5;
    run_scans(2);
    sim_run_ms(300);
    CHECK_NEAR(ar32(LVL_DET_MDBM) - before, 5.0, 1.8);
    CHECK((int16_t)pod_reg16(REG_DET_A) - before12 <= 2);
    /* a scan a second, each converter's channels in turn */
    uint32_t s0 = adc16_scans(), c0 = sim_a16_conversions[0];
    sim_run_ms(10000);
    CHECK(adc16_scans() - s0 >= 9 && adc16_scans() - s0 <= 11);
    CHECK_EQ((sim_a16_conversions[0] - c0 + ADC16_NCH / ADC16_N / 2) / (ADC16_NCH / ADC16_N), adc16_scans() - s0);
    CHECK_EQ(ar(A16_SCANS), (uint16_t)adc16_scans());
    CHECK_EQ(sim_a16_illegal, 0);
    CHECK_EQ(sim_i2c2_overlaps, 0);
    /* the block is read-only, and past its last register reads 0 */
    uint16_t bw = pod_reg16(REG_BAD_WRITES);
    pod_wreg16((uint16_t)(A16_OFF + A16_FAULTS), 0xFFFF);
    CHECK_EQ(ar(A16_FAULTS), 0);
    (void)bw;
    CHECK_EQ(ar(0xF0), 0);
}

static void t_a16_cal(void)
{
    /* the output detectors' CAL (slope and intercept, the ones the pMCU's 12-bit readings use) scales these too */
    boot();
    env.det_mv[0] = env.det_mv[1] = 628.0;
    run_scans(2);
    CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(628.0), 1.5);
    pod_wreg16((uint16_t)(REG_CAL + CAL_DET_INTERCEPT(0)), (uint16_t)(int16_t)-3400);
    pod_wreg16((uint16_t)(REG_CAL + CAL_DET_SLOPE(0)), 37000);
    run_scans(2);
    CHECK_NEAR(ar32(LVL_DET_MDBM), (628.0 / 37.0 - 34.0) * 1000.0, 1.5);
    CHECK_NEAR(ar32(LVL_DET_MDBM + 4), det_mdbm(628.0), 1.5);          /* B keeps its own */
    pod_wreg16((uint16_t)(REG_CAL + CAL_DET_SLOPE(0)), 0);              /* a zero slope: the default */
    pod_wreg16((uint16_t)(REG_CAL + CAL_DET_INTERCEPT(0)), 0xFFFF);
    run_scans(2);
    CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(628.0), 1.5);
}

static void t_a16_missing(void)
{
    /* each converter missing from boot: its fault bit after three scans (here, in SENS_FAULTS and STATUS[14], latched),
     * its readings "not valid"; back, cleared after eight clean scans.  Another converter is not disturbed */
    for (int d = 0; d < ADC16_N; d++) {
        sim_reset();
        senv.nak[SIM_S_A16 + d] = 1;
        app_init();
        run_to_scan(2);
        CHECK_EQ(ar(A16_FAULTS), 0);                    /* two scans: not yet */
        run_to_scan(3);
        CHECK_EQ(ar(A16_FAULTS), 1u << d);              /* the third */
        sim_run_ms(1300);                               /* SENS_FAULTS is published once a slow cycle */
        CHECK_EQ(ar(A16_FAULTS), 1u << d);
        CHECK_EQ(sr(SENS_FAULTS), SF_ADC16(d));
        CHECK(pod_reg16(REG_STATUS) & ST_MON_FAULT);
        CHECK(pod_reg16(REG_ALERT_LATCH) & ST_MON_FAULT);
        CHECK(ar(A16_ERRORS) >= 3);
        uint16_t v = ar(A16_VALID);
        for (int c = 0; c < ADC16_NCH; c++) {
            int mine = ((const adc16_ch_t[])ADC16_CHANNELS)[c].dev == d;
            CHECK_EQ((v >> c) & 1, !mine);
        }
        CHECK_EQ(ar((uint16_t)(A16_TEMP_C100 + 2 * d)), 0x8000);
        CHECK_EQ(ar((uint16_t)(A16_AVDD_MV + 2 * d)), 0x8000);
#ifdef ADC16_PER_LANE
        CHECK_EQ(ar32((uint16_t)(LVL_DET_MDBM + 4 * d)), NA32);
        CHECK_EQ(ar32((uint16_t)(LVL_RAIL_UV + 4 * d)), NA32);
        CHECK_EQ(ar32((uint16_t)(LVL_NTC_MC + 4 * d)), NA32);
        CHECK_NEAR(ar32((uint16_t)(LVL_DET_MDBM + 4 * (1 - d))), det_mdbm(628.0), 1.5);
        CHECK_NEAR(ar32((uint16_t)(LVL_RAIL_UV + 4 * (1 - d))), senv.cml_ff_mv[1 - d] * 1000.0, 65);
#else
        CHECK_EQ(ar32(LVL_DET_MDBM), NA32);
        CHECK_EQ(ar32(LVL_RAIL_UV + 4), NA32);
#endif
        CHECK_EQ(sr(SENS_ALARM), 0);                    /* unknown is no alarm */
        /* the rest of the sensors' bus carries on */
        CHECK_NEAR((int16_t)sr(SENS_VTUNE_MV), 1500, 1);
        senv.nak[SIM_S_A16 + d] = 0;
        run_scans(6);
        CHECK_EQ(ar(A16_FAULTS), 1u << d);              /* six clean scans: still held */
        run_scans(4);
        sim_run_ms(1300);
        CHECK_EQ(ar(A16_FAULTS), 0);
        CHECK_EQ(sr(SENS_FAULTS), 0);
        CHECK_EQ(pod_reg16(REG_STATUS) & ST_MON_FAULT, 0);
        CHECK_EQ(ar(A16_VALID), ALL_CH);
        CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(628.0), 1.5);
    }
    /* its supply gone in flight (+3V3_RF's regulator): the same fault; and it comes back reset, which costs nothing */
    boot();
    env.ldo_fail[1] = 1;
    run_scans(5);
    CHECK_EQ(ar(A16_FAULTS), (1u << ADC16_N) - 1);
    CHECK_EQ(ar(A16_VALID), 0);
    env.ldo_fail[1] = 0;
    run_scans(12);
    CHECK_EQ(ar(A16_FAULTS), 0);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(sim_a16_illegal, 0);
}

static void t_a16_lost(void)
{
    /* one conversion lost, each way: counted, never published, the scan after it clean, and no fault from one */
    boot();
    env.det_mv[0] = 628.0;
    env.det_mv[1] = 500.0;
    run_scans(3);
    int32_t good = ar32(LVL_DET_MDBM);
    CHECK_NEAR(good, det_mdbm(628.0), 1.5);

    /* (a) a data read with a bit flipped: the CRC */
    uint16_t e0 = ar(A16_ERRORS);
    senv.a16_bad_crc[0] = 1;
    run_scans(1);
    CHECK_EQ(ar(A16_ERRORS), e0 + 1);
    CHECK_EQ(ar(A16_FAULTS), 0);
    CHECK(ar(A16_VALID) != ALL_CH);
    for (int c = 0; c < ADC16_NCH; c++) {
        const adc16_ch_t row = ((const adc16_ch_t[])ADC16_CHANNELS)[c];
        if (row.kind == A16K_DET && row.dev == 0 && !((ar(A16_VALID) >> c) & 1))
            CHECK_EQ(ar32((uint16_t)(LVL_DET_MDBM + 4 * row.slot)), NA32);
        if (row.kind == A16K_DET && ((ar(A16_VALID) >> c) & 1))
            CHECK_NEAR(ar32((uint16_t)(LVL_DET_MDBM + 4 * row.slot)), det_mdbm(row.slot ? 500.0 : 628.0), 1.5);
    }
    run_scans(1);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(ar(A16_ERRORS), e0 + 1);
    CHECK_EQ(ar32(LVL_DET_MDBM), good);

    /* (b) a write of register 0 that lands with a MUX bit flipped (another input selected: on rp13 DET_B where DET_A
     * was meant): the read-back catches it before the conversion starts, so B's level is never published as A's */
    e0 = ar(A16_ERRORS);
    uint32_t conv0 = sim_a16_conversions[0];
    senv.a16_wr_flip[0] = 1;
    run_scans(1);
    CHECK_EQ(ar(A16_ERRORS), e0 + 1);
    CHECK_EQ(sim_a16_conversions[0], conv0);            /* that converter's scan stopped at the read-back */
    CHECK_EQ(ar(A16_VALID) & 1, 0);
    {
        const adc16_ch_t row0 = ((const adc16_ch_t[])ADC16_CHANNELS)[0];
        if (row0.kind == A16K_DET)
            CHECK_EQ(ar32((uint16_t)(LVL_DET_MDBM + 4 * row0.slot)), NA32);
    }
    run_scans(1);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(ar32(LVL_DET_MDBM), good);
    CHECK_NEAR(ar32(LVL_DET_MDBM + 4), det_mdbm(500.0), 1.5);

    /* (c) the converter reset while it converts (the general call a TMP117 recovery would send, or a supply dip): its
     * answer then has no counter and no CRC */
    e0 = ar(A16_ERRORS);
    for (int t = 0; t < 3000 && !sim_adc16_converting(0); t++)
        sim_run_ms(1);
    CHECK(sim_adc16_converting(0));
    sim_adc16_power_cycle(0);
    run_scans(1);
    CHECK_EQ(ar(A16_ERRORS), e0 + 1);
    CHECK(ar(A16_VALID) != ALL_CH);
    run_scans(1);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(ar32(LVL_DET_MDBM), good);
    CHECK_EQ(sim_adc16_reg(0, 2) & 0x60, 0x60);         /* set up again: the counter and the CRC */
    CHECK_EQ(sim_a16_illegal, 0);                       /* through all of that, no rule of the data sheet broken */

    /* (d) a conversion that never ends: the counter stays 0 through the retries */
    e0 = ar(A16_ERRORS);
    senv.a16_stuck[0] = 1;
    run_scans(1);
    CHECK_EQ(ar(A16_ERRORS), e0 + 1);
    run_scans(2);
    sim_run_ms(1300);
    CHECK_EQ(ar(A16_FAULTS), 1);                        /* three scans in a row: failed */
    CHECK(sr(SENS_FAULTS) & SF_ADC16(0));
    senv.a16_stuck[0] = 0;
    sim_adc16_power_cycle(0);
    run_scans(10);
    CHECK_EQ(ar(A16_FAULTS), 0);
    CHECK_EQ(ar32(LVL_DET_MDBM), good);

    /* (e) the oscillator at its slow end (+2 %), and well past it (+9 %, which the retries cover): nothing lost */
    e0 = ar(A16_ERRORS);
    uint32_t ill0 = sim_a16_illegal;                    /* (the stuck conversions above had registers written under them) */
    senv.a16_osc = 0.02;
    run_scans(3);
    senv.a16_osc = 0.09;
    run_scans(3);
    CHECK_EQ(ar(A16_ERRORS), e0);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(sim_a16_illegal, ill0);
    senv.a16_osc = 0.40;                                /* far out: lost, and said so */
    run_scans(1);
    CHECK(ar(A16_ERRORS) > e0);
    senv.a16_osc = 0.0;
    run_scans(2);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_EQ(ar32(LVL_DET_MDBM), good);
}

static void t_a16_alarm(void)
{
    /* a tap outside its window: A16_ALARM after two scans, SENS_ALARM[3], STATUS[2] and the latch; back, cleared */
    boot();
    run_scans(2);
    CHECK_EQ(ar(A16_ALARM), 0);
    senv.cml_ff_mv[1] = 2250.0;
    run_scans(1);
    CHECK_EQ(ar(A16_ALARM), 0);                         /* one scan: held off */
    run_scans(2);
    sim_run_ms(1300);
    CHECK_EQ(ar(A16_ALARM), 1u << ADC16_CH_CML_B);
    CHECK_EQ(sr(SENS_ALARM), SA_ADC16);
    CHECK(pod_reg16(REG_STATUS) & ST_SENS_ALARM);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_SENS_ALARM);
    CHECK_NEAR(ar32(LVL_RAIL_UV + 4), 2250000, 65);     /* still measured and published */
    CHECK_EQ(ar(A16_FAULTS), 0);
    senv.cml_ff_mv[1] = 2523.0;
    run_scans(3);
    sim_run_ms(1300);
    CHECK_EQ(ar(A16_ALARM), 0);
    CHECK_EQ(sr(SENS_ALARM), 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_SENS_ALARM, 0);
    /* too high as well */
    senv.cml_ff_mv[0] = 2700.0;
    run_scans(3);
    CHECK_EQ(ar(A16_ALARM), 1u << ADC16_CH_CML_A);
    senv.cml_ff_mv[0] = 2531.0;
    /* a muted channel's detector at its floor is no alarm (no window on the detectors) */
    env.det_mv[0] = env.det_mv[1] = 150.0;
    run_scans(4);
    CHECK_EQ(ar(A16_ALARM), 0);
    CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(150.0), 1.5);
}

static void t_a16_range(void)
{
    /* an input past the reference: the code sits at the end of its range, A16_OVER says so and nothing is published */
    boot();
    senv.cml_ff_mv[0] = 4200.0;                         /* a 2.1 V tap against 2.048 V */
    run_scans(2);
    CHECK_EQ(ar(A16_OVER) & (1u << ADC16_CH_CML_A), 1u << ADC16_CH_CML_A);
    CHECK_EQ(ar(A16_VALID) & (1u << ADC16_CH_CML_A), 0);
    CHECK_EQ(ar32(LVL_RAIL_UV), NA32);
    CHECK_EQ(ar(A16_FAULTS), 0);                        /* the converter is fine */
    CHECK_EQ(ar(A16_ERRORS), 0);
    CHECK_NEAR(ar32(LVL_RAIL_UV + 4), 2523000, 65);
    senv.cml_ff_mv[0] = 2531.0;
    run_scans(2);
    CHECK_EQ(ar(A16_OVER), 0);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    /* a detector across its whole range, 0.19 to 1.83 V, at gain 1 */
    static const double mv[] = { 190.0, 400.0, 1000.0, 1500.0, 1830.0 };
    for (unsigned i = 0; i < sizeof mv / sizeof mv[0]; i++) {
        env.det_mv[0] = env.det_mv[1] = mv[i];
        run_scans(2);
        CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(mv[i]), 1.5);
        CHECK_NEAR(ar32(LVL_DET_MDBM + 4), det_mdbm(mv[i]), 1.5);
        CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_DET_A)), 0);
    }
    CHECK_EQ(ar(A16_OVER), 0);
    CHECK_EQ(sim_a16_illegal, 0);
}

static uint32_t tick_max_scan_ms, tick_scan_t0, tick_last_scans;
static int tick_conv_overlap;
static void tick(void)
{
    uint32_t s = adc16_scans();
    int any = 0, both = 1;
    for (int d = 0; d < ADC16_N; d++) {
        if (sim_adc16_converting(d)) any = 1; else both = 0;
    }
    if (ADC16_N > 1 && both)
        tick_conv_overlap = 1;
    if (any && !tick_scan_t0)
        tick_scan_t0 = (uint32_t)(sim_us / 1000);
    if (s != tick_last_scans) {
        uint32_t dt = (uint32_t)(sim_us / 1000) - tick_scan_t0;
        if (tick_scan_t0 && dt > tick_max_scan_ms)
            tick_max_scan_ms = dt;
        tick_scan_t0 = 0;
        tick_last_scans = s;
    }
}

static void t_a16_bus(void)
{
    /* the bus shared: the other schedules keep their rates beside the converters' traffic, a scan fits well inside its
     * second, and with two converters their conversions run side by side */
    boot();
    tick_max_scan_ms = tick_scan_t0 = 0;
    tick_conv_overlap = 0;
    tick_last_scans = adc16_scans();
    sim_tick_hook = tick;
    uint32_t cyc0 = sensors_cycles(), tr0 = sim_i2c2_transactions;
#ifdef SENS_CC_ADDR
    uint32_t cc0 = sensors_cc_readings();
#endif
    sim_run_ms(20000);
    sim_tick_hook = 0;
    CHECK(sensors_cycles() - cyc0 >= 18);
#ifdef SENS_CC_ADDR
    CHECK(sensors_cc_readings() - cc0 >= 1900);         /* every 10 ms: at most 5 % late or lost to the bus */
#endif
    CHECK(sr(SENS_IMU_SAMPLES) >= 45);
    CHECK_EQ(sim_i2c2_overlaps, 0);
    CHECK_EQ(ar(A16_ERRORS), 0);
    CHECK_EQ(sr(SENS_FAULTS), 0);
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_SENSORS, 0);
    printf("    a scan of %d channels on %d converter(s): %u ms at most; %u transactions on the bus in 20 s\n",
           ADC16_NCH, ADC16_N, (unsigned)tick_max_scan_ms, (unsigned)(sim_i2c2_transactions - tr0));
    CHECK(tick_max_scan_ms > 0 && tick_max_scan_ms < 600);
    CHECK_EQ(tick_conv_overlap, ADC16_N > 1);
    /* a slow bus (every transaction 12 ms): scans stretch, nothing is lost or mis-read */
    env.i2c2_busy_polls = 10;
    run_scans(3);
    CHECK_EQ(ar(A16_ERRORS), 0);
    CHECK_EQ(ar(A16_VALID), ALL_CH);
    CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(628.0), 1.5);
    env.i2c2_busy_polls = 0;
}

#ifdef ADC16_PER_LANE
static void set_ff(double t_c) { senv.ff_temp_c[0] = t_c; senv.ff_temp_c[1] = t_c - 0.8; }

/* the ranging rule's invariant: the code between 7/16 and 15/16 of full scale, unless the gain is at its end */
static void check_ranged(int c)
{
    int code = (int16_t)ar((uint16_t)(A16_CODE + 2 * c)), g = ar8((uint16_t)(A16_GAIN + c));
    CHECK(code <= 30720);
    CHECK(code >= 14336 || g == 6);
    CHECK(g <= 6);
}

static void t_a16_ntc(void)
{
    /* the thermistors over the whole range: the gain follows the reading (1 at -30 C, 64 when hot), and the published
     * temperature stays within the converter's step of the truth */
    boot();
    static const struct { double t; double tol_mk; } pt[] = {
        { -30.0, 3 }, { -10.0, 3 }, { 5.0, 3 }, { 25.0, 3 }, { 45.0, 3 }, { 55.0, 4 }, { 62.0, 4 }, { 65.0, 4 },
        { 68.0, 4 }, { 70.0, 4 }, { 85.0, 5 }, { 110.0, 8 }, { 70.0, 4 }, { 60.0, 4 }, { 40.0, 3 }, { 0.0, 3 },
    };
    for (unsigned i = 0; i < sizeof pt / sizeof pt[0]; i++) {
        set_ff(pt[i].t);
        run_scans(8);
        CHECK_NEAR(ar32(LVL_NTC_MC), pt[i].t * 1000.0, pt[i].tol_mk);
        CHECK_NEAR(ar32(LVL_NTC_MC + 4), (pt[i].t - 0.8) * 1000.0, pt[i].tol_mk);
        CHECK_NEAR(ar32(LVL_NTC_COHM) / 100.0, ntc_ohm(pt[i].t), ntc_ohm(pt[i].t) * 1.2e-4 + 0.06);
        check_ranged(ADC16_CH_NTC_A);
        check_ranged(ADC16_CH_NTC_B);
        CHECK_EQ(ar(A16_VALID), ALL_CH);
        if (pt[i].t <= -30.0)
            CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_NTC_A)), 0);
        if (pt[i].t >= 65.0)
            CHECK_EQ(ar8((uint16_t)(A16_GAIN + ADC16_CH_NTC_A)), 6);
    }
    CHECK_EQ(ar(A16_OVER), 0);
    /* in regulation the gain holds: +-0.2 C about each set point from 55 to 70 C, reached from below and from above,
     * moves it once at most (a set point that sits on a threshold), and every scan's reading is good */
    for (int from_above = 0; from_above < 2; from_above++)
        for (double sp = 55.0; sp <= 70.0; sp += 0.5) {
            set_ff(from_above ? 78.0 : 45.0);
            run_scans(8);
            set_ff(sp);
            run_scans(8);
            uint8_t g = ar8((uint16_t)(A16_GAIN + ADC16_CH_NTC_A));
            int changes = 0;
            for (int k = 0; k < 30; k++) {
                double t = sp + 0.2 * sin(k * 1.3);
                set_ff(t);
                run_scans(1);
                uint8_t g2 = ar8((uint16_t)(A16_GAIN + ADC16_CH_NTC_A));
                changes += g2 != g;
                g = g2;
                CHECK_NEAR(ar32(LVL_NTC_MC), t * 1000.0, 4);
            }
            CHECK(changes <= 1);
        }
    /* a warm-up and a cool-down at 0.5 C/s: every scan's reading valid and near the truth (a scan behind at most) */
    int invalid = 0;
    double worst = 0.0;
    for (int dir = 0; dir < 2; dir++) {
        for (int k = 0; k <= 100; k++) {
            double t = dir ? 70.0 - 0.5 * k : 20.0 + 0.5 * k;
            set_ff(t);
            run_scans(1);
            if (k < 8)
                continue;                               /* the gain settling at the start of each ramp */
            int32_t mc = ar32(LVL_NTC_MC);
            if (mc == NA32 || !((ar(A16_VALID) >> ADC16_CH_NTC_A) & 1))
                invalid++;
            else if (fabs(mc / 1000.0 - t) > worst)
                worst = fabs(mc / 1000.0 - t);
        }
    }
    printf("    ramps at 0.5 C/s: %d scans without a reading, worst lag %.3f C\n", invalid, worst);
    CHECK_EQ(invalid, 0);
    CHECK(worst < 0.05);
    /* an open thermistor: the reference collapses and the code clips; a short reads 0 ohm and no temperature */
    set_ff(65.0);
    run_scans(8);
    senv.ntc_open[0] = 1;
    run_scans(8);
    CHECK_EQ(ar32(LVL_NTC_MC), NA32);
    CHECK_EQ(ar(A16_VALID) & (1u << ADC16_CH_NTC_A), 0);
    CHECK(ar(A16_OVER) & (1u << ADC16_CH_NTC_A));
    CHECK_NEAR(ar32(LVL_NTC_MC + 4), 64200, 3);         /* lane B's, and lane A's other channels, untouched */
    CHECK_NEAR(ar32(LVL_DET_MDBM), det_mdbm(628.0), 1.5);
    CHECK_EQ(ar(A16_FAULTS), 0);
    senv.ntc_open[0] = 0;
    senv.ntc_short[0] = 1;
    run_scans(8);
    CHECK_EQ(ar32(LVL_NTC_MC), NA32);
    CHECK_EQ(ar32(LVL_NTC_COHM), 0);
    senv.ntc_short[0] = 0;
    run_scans(8);
    CHECK_NEAR(ar32(LVL_NTC_MC), 65000, 3);
}
#endif

TESTS(adc16_tests) = {
    T(t_a16_readings), T(t_a16_cal), T(t_a16_missing), T(t_a16_lost), T(t_a16_alarm), T(t_a16_range), T(t_a16_bus),
#ifdef ADC16_PER_LANE
    T(t_a16_ntc),
#endif
    { 0, 0 }
};
#else
TESTS(adc16_tests) = { { 0, 0 } };
#endif
