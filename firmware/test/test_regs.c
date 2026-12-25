/* test_regs.c - the registers at 0x4000 + offset (INTERFACES_POD.md 3.2, INTERFACES.md 3.1), over the simulated host
 * bus (the FPGA's I2C). */
#include "board_freq.h"
#include <string.h>
#include "t.h"
#include "sim.h"
#include "app.h"
#include "regs.h"
#include "lmx2572.h"
#include "regs.h"

static void boot_ready(void)
{
    sim_boot();
    sim_run_ms(SIM_BOOT_MS);
}

static void t_defaults(void)
{
    boot_ready();
    CHECK_EQ(pod_reg32(REG_ID), 0x44434852);
    uint8_t id[4];
    pod_read(0x4000, id, 4);
    CHECK(memcmp(id, "RHCD", 4) == 0);                  /* little-endian "DCHR" */
    CHECK_EQ(pod_reg16(REG_VERSION), 0x0100);         /* 1.0: DroneChirp-ECP5 */
    CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_RUN);
    CHECK_EQ(pod_reg32(REG_REF_HZ), REF_HZ_DEFAULT);   /* 125 MHz: the drone's GPSDO */
    CHECK_EQ(pod_reg16(REG_SYSREF_DELAY), 100);
    CHECK_EQ(pod_reg16(REG_ATTEN_A), 127);
    CHECK_EQ(pod_reg16(REG_ATTEN_B), 127);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 6500);
    CHECK_EQ(pod_reg16(REG_HEATER_MAX_MW), HEATER_MAX_MW_DEFAULT);   /* rev B: 7200 */
    CHECK_EQ(pod_reg16(REG_HEATER_GAIN_PCT), 100);
    CHECK_EQ(pod_reg16(REG_RESET_CAUSE), RESET_CAUSE_POWER);
    /* telemetry */
    CHECK_NEAR(pod_reg16(REG_RAIL + 0), 5000, 5);
    CHECK_NEAR(pod_reg16(REG_RAIL + 2), 3300, 8);       /* +3V3_PLL and +3V3_RF: U410 (8 mV LSB) */
    CHECK_NEAR(pod_reg16(REG_RAIL + 4), 3300, 8);
    CHECK_NEAR(pod_reg16(REG_RAIL + 6), 2500, 5);
    CHECK_NEAR(pod_reg16(REG_RAIL + 8), 3300, 5);
    CHECK_EQ(pod_reg16(REG_RAIL + 10), 0);              /* slot 5, the pod's VIO: reserved */
    sim_run_ms(500);                                    /* the TMP117s: configured on the first cycle, read after */
    CHECK_NEAR((int16_t)pod_reg16(REG_TEMP + 0), 2500, 1);
    CHECK_NEAR((int16_t)pod_reg16(REG_TEMP + 6), 2500, 1);
    /* detector (ADL5904, 36.5 mV/dB, -35.2 dBm): 628 mV -> 628 / 36.5 - 35.2 = -17.99 dBm, the nominal -18 */
    CHECK_NEAR((int16_t)pod_reg16(REG_DET_A), -1800, 3);
    CHECK_NEAR((int16_t)pod_reg16(REG_DET_B), -1800, 3);
    /* the ends of its range: 190 mV -> -29.99 dBm, 1830 mV -> +14.94 dBm */
    env.det_mv[0] = 190;
    env.det_mv[1] = 1830;
    sim_run_ms(10);
    CHECK_NEAR((int16_t)pod_reg16(REG_DET_A), -2999, 3);
    CHECK_NEAR((int16_t)pod_reg16(REG_DET_B), 1494, 3);
    env.det_mv[0] = env.det_mv[1] = 628;
    sim_run_ms(10);
    uint32_t up0 = pod_reg32(REG_UPTIME_S);
    sim_run_ms(2000);
    CHECK_EQ(pod_reg32(REG_UPTIME_S), up0 + 2);
    env.pps_edges = 7;
    sim_run_ms(2);
    CHECK_EQ(pod_reg32(REG_PPS_COUNT), 7);
}

static void t_attenuators(void)
{
    boot_ready();
    CHECK_EQ(sim_atten(0), 127);
    CHECK(sim_atten_latches(0) >= 1);                   /* written once at power-up */
    pod_wreg16(REG_ATTEN_A, 40);
    sim_run_ms(2);
    CHECK_EQ(sim_atten(0), 40);
    CHECK_EQ(sim_atten(1), 127);
    /* both in one transaction (4 bytes from 0x4010) */
    uint8_t b[4] = { 3, 0, 100, 0 };
    pod_write(0x4000 + REG_ATTEN_A, b, 4);
    sim_run_ms(2);
    CHECK_EQ(sim_atten(0), 3);
    CHECK_EQ(sim_atten(1), 100);
    /* out of range: rejected whole, counted */
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_ATTEN_A, 128);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_ATTEN_A), 3);
    CHECK_EQ(sim_atten(0), 3);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 1);
    /* +5V drops and returns, and +3V3_RF with it: the PE43711s power up at 31.75 dB and the firmware, once +5V has
     * been back LDO_SETTLE_MS, sends the registers again */
    env.v5_mv = 0;
    sim_run_ms(50);
    env.v5_mv = 5000;
    sim_run_ms(SIM_BOOT_MS);
    CHECK_EQ(sim_atten(0), 3);
    CHECK_EQ(sim_atten(1), 100);
}

static void t_read_only_and_control(void)
{
    boot_ready();
    uint16_t st = pod_reg16(REG_STATUS);
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_STATUS, 0xFFFF);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_STATUS), st);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 2);
    /* CONTROL[3] re-programs the PLL and clears itself */
    uint32_t p0 = pll_program_count();
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_PLL_REPROG);
    sim_run_ms(5);
    CHECK_EQ(pll_program_count(), p0 + 1);
    CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_RUN);
    /* CONTROL[4]: a SYNC pulse on PB5 */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_PLL_SYNC);
    sim_run_ms(1);
    CHECK_EQ(sim_pin(PIN_PLL_SYNC), 1);
    sim_run_ms(5);
    CHECK_EQ(sim_pin(PIN_PLL_SYNC), 0);
    CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_RUN);
    /* setpoint and limits */
    pod_wreg16(REG_SETPOINT, 7000);
    pod_wreg16(REG_HEATER_MAX_MW, 3000);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 7000);
    CHECK_EQ(pod_reg16(REG_HEATER_MAX_MW), 3000);
    pod_wreg16(REG_SETPOINT, 9000);                     /* above 80 C: rejected */
    pod_wreg16(REG_HEATER_MAX_MW, HEATER_MAX_MW_LIMIT + 1);   /* above the limit: rejected */
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_SETPOINT), 7000);
    CHECK_EQ(pod_reg16(REG_HEATER_MAX_MW), 3000);
}

static void t_ref_hz(void)
{
    boot_ready();
    CHECK_EQ(pll_locked(), 1);
    env.ref_hz = 25e6;
    pod_wreg32(REG_REF_HZ, 25000000);
    sim_run_ms(50);
    CHECK_EQ(pod_reg32(REG_REF_HZ), 25000000);
    CHECK_EQ(pll_locked(), 1);
    CHECK_NEAR(lmx.fvco, BOARD_FVCO, 1);
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg32(REG_REF_HZ, 12345678);                   /* no plan for it */
    sim_run_ms(2);
    CHECK_EQ(pod_reg32(REG_REF_HZ), 25000000);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 1);
}

static void t_alert_latch_and_bootkey(void)
{
    boot_ready();
    sim_run_ms(200);
    lmx.force_unlock = 1;
    sim_run_ms(10);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_PLL_LOCKED);
    CHECK_EQ(sim_alert_n(), 0);
    lmx.force_unlock = 0;
    sim_run_ms(300);                                    /* re-programmed, locked again */
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(sim_alert_n(), 0);                  /* still latched */
    pod_wreg16(REG_ALERT_LATCH, ST_PLL_LOCKED);         /* write 1 to clear */
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_PLL_LOCKED, 0);
    CHECK_EQ(sim_alert_n(), 1);
    CHECK_EQ(pod_reg16(REG_LOCK_LOSSES), 1);
    /* the masked case: CONTROL[8] off, a lock loss is not latched (the latch takes what ALERT_N showed; the pin is
     * gone since 2026-11-27), though LOCK_LOSSES counts it */
    pod_wreg16(REG_CONTROL, CONTROL_RUN & ~CTL_ALERT_LOCK);
    lmx.force_unlock = 1;
    sim_run_ms(10);
    lmx.force_unlock = 0;
    CHECK_EQ(pod_reg16(REG_ALERT_LATCH) & ST_PLL_LOCKED, 0);
    CHECK_EQ(pod_reg16(REG_LOCK_LOSSES), 2);
    CHECK_EQ(sim_alert_n(), 1);
    /* boot key */
    pod_wreg16(REG_BOOT_KEY, 0x1234);
    sim_run_ms(2);
    CHECK_EQ(sim_bootloader_requested, 0);
    pod_wreg16(REG_BOOT_KEY, 0xB007);
    sim_run_ms(2);
    CHECK_EQ(sim_bootloader_requested, 1);
    CHECK_EQ(sim_boot_req_ff_en, 0);                   /* everything safe before the reset */
    CHECK_EQ(sim_boot_req_refbuf, REFBUF_HIZ);
    CHECK_EQ(sim_boot_req_ce, 0);
}

static void t_cal(void)
{
    boot_ready();
    CHECK_EQ(pod_reg16(REG_FAULTS) & FAULT_CAL, 0);     /* a board in service: its CAL block is valid */
    sim_reset();
    sim_cal_blank();
    app_init();
    sim_run_ms(SIM_BOOT_MS);
    CHECK(pod_reg16(REG_FAULTS) & FAULT_CAL);           /* erased flash: defaults, flagged */
    /* a temperature offset of +0.5 C on sensor 2, a different detector intercept on channel B */
    pod_wreg16(REG_CAL + CAL_TEMP_OFFSET(2), 50);
    pod_wreg16(REG_CAL + CAL_DET_INTERCEPT(1), (uint16_t)(int16_t)-3400);
    sim_run_ms(550);                                    /* two cycles: one reading may be left out (tmp117.c, Data_Ready) */
    CHECK_NEAR((int16_t)pod_reg16(REG_TEMP + 4), 2550, 1);
    CHECK_NEAR((int16_t)pod_reg16(REG_DET_B), -1680, 3);            /* 628 / 36.5 - 34.0 */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_CAL_SAVE);
    sim_run_ms(2);
    CHECK_EQ(sim_cal_saves, 1);
    CHECK_EQ(pod_reg16(REG_CONTROL), CONTROL_RUN);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 9), 0);
    CHECK_EQ(crc16_ccitt(sim_cal_flash, CAL_CRC_OFF), (sim_cal_flash[CAL_CRC_OFF] << 8) | sim_cal_flash[CAL_CRC_OFF + 1]);
    /* a reset keeps the flash: the calibration comes back */
    uint8_t keep[128];
    memcpy(keep, sim_cal_flash, 128);
    sim_reset();
    memcpy(sim_cal_flash, keep, 128);
    app_init();
    sim_run_ms(300);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 9), 0);
    CHECK_NEAR((int16_t)pod_reg16(REG_TEMP + 4), 2550, 1);
    /* a corrupted block is refused */
    keep[5] ^= 0x40;
    sim_reset();
    memcpy(sim_cal_flash, keep, 128);
    app_init();
    sim_run_ms(300);
    CHECK(pod_reg16(REG_FAULTS) & (1u << 9));
    CHECK_NEAR((int16_t)pod_reg16(REG_TEMP + 4), 2500, 1);
}

static void t_no_torn_reads(void)
{
    /* the main loop changes a 32-bit register between the bytes of a read: the host still gets one value, the
     * one in the snapshot taken when the read started */
    boot_ready();
    uint8_t a[2] = { 0x40, REG_UPTIME_S };
    regs_set32(REG_UPTIME_S, 0x00FFFFFFu);
    CHECK_EQ(bus_write(0x31, a, 2), 2);
    CHECK_EQ(i2cs_start(0x31, 1), 1);
    uint8_t b0 = i2cs_read_byte(1);
    regs_set32(REG_UPTIME_S, 0x01000000u);             /* the carry ripples into the top byte */
    uint8_t b1 = i2cs_read_byte(1), b2 = i2cs_read_byte(1), b3 = i2cs_read_byte(0);
    i2cs_stop();
    CHECK_EQ((uint32_t)b0 | ((uint32_t)b1 << 8) | ((uint32_t)b2 << 16) | ((uint32_t)b3 << 24), 0x00FFFFFFu);
}

TESTS(regs_tests) = {
    T(t_defaults), T(t_attenuators), T(t_read_only_and_control), T(t_ref_hz), T(t_alert_latch_and_bootkey),
    T(t_cal), T(t_no_torn_reads), { 0, 0 },
};
