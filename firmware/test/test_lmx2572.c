/* test_lmx2572.c - the PLL driver against the LMX2572 model: power-up order, the word sequence, lock, SYSREF,
 * reference autodetection, the delay mapping (against Table 140 from the generator), lock loss. */
#include "board_freq.h"
#include <math.h>
#include "t.h"
#include "sim.h"
#include "app.h"
#include "regs.h"
#include "lmx2572.h"
#include "gen/lmx2572_regs.h"
#include "gen/lmx2572_delay_table.h"

static void t_power_up_sequence(void)
{
    sim_reset();
    env.v5_mv = 0;                          /* no +5V yet: its LDOs (+3V3_PLL, +3V3_RF) are off */
    app_init();
    sim_run_ms(100);
    CHECK_EQ(sim_pin(PIN_PLL_CE), 0);
    CHECK_EQ(sim_spi_enabled(), 0);
    CHECK_EQ(lmx.words, 0);
    /* +5V arrives: the LDOs soft-start over ~100 ms; CE rises once U410 has read +3V3_PLL in range, at least
     * MON_INA_FRESH_MS after +5V came up (a reading from before would not count) */
    env.v5_mv = 5000;
    uint64_t t0 = sim_us, t_ce = 0;
    for (int i = 0; i < 400 && !sim_pin(PIN_PLL_CE); i++) {
        sim_run_ms(5);
        CHECK(sim_pin(PIN_PLL_CE) == 0 || env.v3v3_pll_mv >= RAIL_3V3_MIN);
    }
    t_ce = sim_us;
    CHECK_EQ(sim_pin(PIN_PLL_CE), 1);
    CHECK(t_ce - t0 >= MON_INA_FRESH_MS * 1000u);
    CHECK(t_ce - t0 <= (MON_INA_FRESH_MS + 2 * MON_PERIOD_MS) * 1000u);
    sim_run_ms(50);                                     /* the programming, the lock and SysRefReq */
    CHECK_EQ(lmx.abs_max_violations, 0);    /* nothing driven high while the rail was down */
    CHECK_EQ(lmx.prog_before_ce_wait, 0);   /* >= 500 us between CE and the first word (7.5.1.1 step 3) */
    CHECK_EQ(lmx.bad_frames, 0);
    CHECK_EQ(lmx.resets, 1);                /* step 5: R0 with RESET = 1 */
    /* step 6: R125 ... R1, then R0 (R107-R113 are read-only and skipped) */
    int i = 0, ok = 1;
    for (int r = 125; r >= 1; r--) {
        if (r >= 107 && r <= 113)
            continue;
        if (lmx.order[i++] != r)
            ok = 0;
    }
    CHECK(ok);
    CHECK_EQ(lmx.order[i], 0);
    CHECK_EQ(lmx.order_n, i + 1);
    CHECK_EQ(lmx.calibrations, 1);
    CHECK_EQ(lmx.locked, 1);
    CHECK_NEAR(lmx.fvco, BOARD_FVCO, 1);
    CHECK_NEAR(lmx.foutb, BOARD_FOUTB, 1);
    CHECK_EQ(lmx.sysref_running, 0);        /* SYSREF off on DroneChirp-ECP5: RFoutB is the channel divider */
    CHECK_EQ(sim_pin(PIN_PLL_SYSREFREQ), 1);
    CHECK_EQ(pll_state(), PLL_RUNNING);
    CHECK_EQ(lmx.r[0] & (1u << 14), 1u << 14);   /* VCO_PHASE_SYNC_EN */
    CHECK_EQ((lmx.r[45] >> 11) & 3, 1);          /* OUTA_MUX = VCO */
    CHECK_EQ(lmx.r[46] & 3, BOARD_OUTB_MUX);     /* OUTB_MUX = channel divider */
    CHECK_EQ((lmx.r[75] >> 6) & 0x1F, BOARD_CHDIV_CODE);   /* CHDIV = 16 */
    CHECK_EQ(lmx.r[44] & 0xC0, 0);               /* both outputs powered */
    /* without U410 (not answering), the gate falls back to +5V in range for LDO_SETTLE_MS */
    sim_reset();
    env.mon_nak[0] = 1;
    env.v5_mv = 0;
    app_init();
    sim_run_ms(100);
    env.v5_mv = 5000;
    sim_run_ms(LDO_SETTLE_MS - 20);
    CHECK_EQ(sim_pin(PIN_PLL_CE), 0);
    CHECK(env.v3v3_pll_mv >= 3300.0 - 1e-6);    /* the model's LDO is up well before */
    sim_run_ms(80);
    CHECK_EQ(sim_pin(PIN_PLL_CE), 1);
    CHECK_EQ(lmx.abs_max_violations, 0);
    sim_run_ms(100);
    CHECK_EQ(pll_locked(), 1);
}

static void t_each_reference(void)
{
    static const double refs[4] = { 10e6, 25e6, 50e6, 100e6 };
    for (int i = 0; i < 4; i++) {
        sim_boot();
        env.ref_hz = refs[i];
        sim_run_ms(30);
        pod_wreg32(REG_REF_HZ, (uint32_t)refs[i]);
        sim_run_ms(SIM_BOOT_MS);
        CHECK_EQ(pll_locked(), 1);
        CHECK_NEAR(lmx.fvco, BOARD_FVCO, 1);
        CHECK_NEAR(lmx.foutb, BOARD_FOUTB, 1);
        CHECK_EQ(pll_ref_hz(), (uint32_t)refs[i]);
        /* the LTC6957-1's filter: FILTA low from 100 MHz up; FILTB is strapped high and reads 1 */
        CHECK_EQ(sim_pin(PIN_REF_FILTA), refs[i] >= 100e6 ? 0 : 1);
        CHECK_EQ(pod_reg16(REG_REF_FILT), refs[i] >= 100e6 ? 2 : 3);
    }
    /* the host's override: FILTA low and high by hand (FILTB/FILTA H/L 160 MHz, H/H 50 MHz), then back to
     * automatic.  A written FILTB bit is ignored (reads 1) and not counted as a bad write */
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_REF_FILT, 0x8000);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_REF_FILTA), 0);
    CHECK_EQ(pod_reg16(REG_REF_FILT), 0x8002);
    pod_wreg16(REG_REF_FILT, 0x8001);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_REF_FILTA), 1);
    CHECK_EQ(pod_reg16(REG_REF_FILT), 0x8003);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0);
    pod_wreg16(REG_REF_FILT, 0x0000);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_REF_FILTA), 0);            /* 100 MHz plan from the loop above */
    CHECK_EQ(pod_reg16(REG_REF_FILT), 2);
    pod_wreg16(REG_REF_FILT, 0x0010);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 1);
}

static void t_autodetect(void)
{
    /* the drone's GPSDO (125 MHz) and a lab reference (10 MHz) are found by themselves (config.h PLL_AUTO_REFS) */
    static const double found[2] = { 125e6, 10e6 };
    for (int i = 0; i < 2; i++) {
        sim_reset();
        env.ref_hz = found[i];
        app_init();
        sim_run_ms(1500);
        CHECK_EQ(pll_locked(), 1);
        CHECK_NEAR(lmx.fvco, BOARD_FVCO, 1);
        CHECK_EQ(pod_reg32(REG_REF_HZ), (uint32_t)found[i]);
        CHECK(pod_reg16(REG_STATUS) & ST_REF_PRESENT);
    }
    /* 25, 50 and 100 MHz are not tried by autodetect: never locked at the board's VCO frequency by themselves (the
     * ECP5's 125 MHz plan does lock a 100 MHz input, at 4.0 GHz: the reason a lab reference other than 10 MHz is set
     * by hand or stored); written to REF_HZ, or stored in CAL_REF_MHZ, each locks at the right frequency */
    static const double asked[3] = { 25e6, 50e6, 100e6 };
    for (int i = 0; i < 3; i++) {
        sim_reset();
        env.ref_hz = asked[i];
        app_init();
        sim_run_ms(3000);
        CHECK(!pll_locked() || fabs(lmx.fvco - BOARD_FVCO) > 1e6);
        pod_wreg32(REG_REF_HZ, (uint32_t)asked[i]);
        sim_run_ms(1500);
        CHECK_EQ(pll_locked(), 1);
        CHECK_NEAR(lmx.fvco, BOARD_FVCO, 1);
        CHECK_EQ(pod_reg32(REG_REF_HZ), (uint32_t)asked[i]);
        /* stored: the next power-up starts with it */
        pod_wreg16(REG_CAL + CAL_REF_MHZ, (uint16_t)(asked[i] / 1e6));
        pod_wreg16(REG_CONTROL, (uint16_t)(pod_reg16(REG_CONTROL) | CTL_CAL_SAVE));
        sim_run_ms(50);
        sim_mcu_reset(RESET_CAUSE_POWER);
        sim_run_ms(1500);
        CHECK_EQ(pll_locked(), 1);
        CHECK_NEAR(lmx.fvco, BOARD_FVCO, 1);
        CHECK_EQ(pod_reg32(REG_REF_HZ), (uint32_t)asked[i]);
    }
    /* no reference at all: never locks, keeps trying, slowly */
    sim_reset();
    env.ref_hz = 0;
    app_init();
    sim_run_ms(5000);
    CHECK_EQ(pll_locked(), 0);
    CHECK_EQ(pod_reg16(REG_STATUS) & (ST_PLL_LOCKED | ST_REF_PRESENT), 0);
    CHECK(pll_program_count() >= 8);
    CHECK(pll_program_count() <= 40);
    /* the reference arrives: lock follows */
    env.ref_hz = 10e6;
    sim_run_ms(2000);
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(lmx.abs_max_violations, 0);
}

static void t_delay_mapping(void)
{
    /* the firmware's mapping against Table 140 as tools/lmx2572_regs.py transcribed it */
    for (int s = 0; s <= 200; s++) {
        uint8_t d[4];
        lmx2572_delay_dacs((uint16_t)s, d);
        for (int j = 0; j < 4; j++)
            CHECK_EQ(d[j], lmx2572_delay_table[s][j]);
        uint16_t r73, r74;
        lmx2572_delay_regs((uint16_t)s, &r73, &r74);
        CHECK_EQ(r73 & 0x3F, d[0]);
        CHECK_EQ((r73 >> 6) & 0x3F, d[1]);
        CHECK_EQ(r74 & 0x3F, d[2]);
        CHECK_EQ((r74 >> 6) & 0x3F, d[3]);
        CHECK_EQ(r73 >> 12, 0);
        CHECK_EQ(r74 >> 12, 0);                       /* SYSREF_PULSE_CNT 0 */
    }
    /* over the bus: a delay change is two words (R74, R73) and no recalibration */
    sim_boot();
    sim_run_ms(SIM_BOOT_MS);
    uint32_t w0 = lmx.words, c0 = lmx.calibrations;
    pod_wreg16(REG_SYSREF_DELAY, 163);
    sim_run_ms(2);
    CHECK_EQ(lmx.words, w0 + 2);
    CHECK_EQ(lmx.calibrations, c0);
    CHECK_EQ(lmx.r[73], (0 << 6) | 1);
    CHECK_EQ(lmx.r[74], (62 << 6) | 0);
    CHECK_EQ(pll_locked(), 1);
    /* and a re-program keeps the delay */
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_PLL_REPROG);
    sim_run_ms(20);
    CHECK_EQ(lmx.r[73], (0 << 6) | 1);
    CHECK_EQ(lmx.r[74], (62 << 6) | 0);
    pod_wreg16(REG_SYSREF_DELAY, 201);                /* invalid: Table 140 "> 200 Invalid" */
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_SYSREF_DELAY), 163);
}

static void t_lock_loss(void)
{
    sim_boot();
    sim_run_ms(SIM_BOOT_MS);
    CHECK_EQ(pll_state(), PLL_RUNNING);
    /* a short loss: counted, then back without re-programming */
    uint32_t p0 = pll_program_count();
    lmx.force_unlock = 1;
    sim_run_ms(5);
    CHECK_EQ(pll_locked(), 0);
    lmx.force_unlock = 0;
    sim_run_ms(20);
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(pll_lock_losses(), 1);
    CHECK_EQ(pll_program_count(), p0);
    /* a long one: re-programmed */
    lmx.force_unlock = 1;
    sim_run_ms(300);
    lmx.force_unlock = 0;
    sim_run_ms(200);
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(pll_lock_losses(), 2);
    CHECK(pll_program_count() > p0);
    /* +5V goes away (and +3V3_PLL with it): within the ADC's reaction time everything to the PLL goes low and CE
     * drops */
    env.v5_mv = 0;
    sim_run_ms(30);
    CHECK_EQ(sim_pin(PIN_PLL_SYSREFREQ) | sim_pin(PIN_PLL_SYNC), 0);
    CHECK_EQ(sim_pin(PIN_PLL_CE), 0);
    CHECK_EQ(sim_spi_enabled(), 0);
    CHECK_EQ(lmx.abs_max_violations, 0);
    env.v5_mv = 5000;
    sim_run_ms(SIM_BOOT_MS);
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(lmx.abs_max_violations, 0);
    /* +3V3_PLL's LDO failing alone: U410 sees the rail go on its next cycle, and the firmware parks the PLL (CE low,
     * SPI parked) as the old rail monitor did; STATUS[6] and the alert latch say why.  The logic pins sit high on a
     * dead rail until that cycle (up to MON_PERIOD_MS): counted by the model, and no more after */
    env.ldo_fail[0] = 1;
    sim_run_ms(MON_PERIOD_MS + 100);
    CHECK_EQ(sim_pin(PIN_PLL_CE), 0);
    CHECK_EQ(sim_spi_enabled(), 0);
    CHECK_EQ(sim_pin(PIN_PLL_SYSREFREQ) | sim_pin(PIN_PLL_SYNC), 0);
    uint32_t v0 = lmx.abs_max_violations;
    sim_run_ms(3 * MON_PERIOD_MS);
    CHECK_EQ(lmx.abs_max_violations, v0);
    CHECK_EQ(pll_locked(), 0);
    CHECK(pod_reg16(REG_STATUS) & ST_RAIL_BAD);
    CHECK(pod_reg16(REG_ALERT_LATCH) & ST_RAIL_BAD);
    CHECK_NEAR(pod_reg16(REG_RAIL + 2), 0, 8);
    env.ldo_fail[0] = 0;
    sim_run_ms(SIM_BOOT_MS);
    CHECK_EQ(pll_locked(), 1);
    CHECK_EQ(lmx.abs_max_violations, v0);       /* back only once U410 read the rail in range */
}

static void t_plan_table(void)
{
    /* the generated plans: integer N, N = N'/2, 3.75 GHz */
    for (int i = 0; i < LMX2572_NUM_PLANS; i++) {
        const lmx2572_plan_t *p = &lmx2572_plans[i];
        CHECK_EQ((uint64_t)p->fpd_hz * 2u * p->pll_n, BOARD_FVCO_HZ);
        CHECK_EQ(p->ref_hz / p->pll_r, p->fpd_hz);
        CHECK_EQ(p->seq[0], 0x00221Eu);             /* R0 with RESET = 1 */
        CHECK_EQ(p->seq[LMX2572_SEQ_LEN - 1] >> 16, 0);
        CHECK(p->seq[LMX2572_SEQ_LEN - 1] & LMX2572_R0_FCAL_EN);
    }
}

TESTS(lmx_tests) = {
    T(t_power_up_sequence), T(t_each_reference), T(t_autodetect), T(t_delay_mapping), T(t_lock_loss),
    T(t_plan_table), { 0, 0 },
};
