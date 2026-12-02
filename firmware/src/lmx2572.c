/* lmx2572.c - the LMX2572 driver.
 *
 * Power-up (data sheet 7.5.1.1): supplies up (3V3_PLL checked on its ADC pin before any of the PLL's logic pins is
 * driven, since its inputs may not exceed VCC + 0.3 V), CE high, wait 500 us, then R0 with RESET = 1 and the
 * register sequence R125 ... R1, R0 from src/gen/lmx2572_regs.h.  The final R0 write has FCAL_EN = 1, which starts
 * the VCO calibration (7.3.5).  MUXout is lock detect (MUXOUT_LD_SEL = 1, LD_TYPE = 1: calibration done and Vtune
 * in range).  After lock, SysRefReq rises: in master mode that starts the continuous SYSREF on RFoutB (7.3.14).
 *
 * R0 is never written again except to re-program: every write of R0 needs FCAL_EN = 1 ("Writing 0 to this field is
 * prohibited", Table 8) and so recalibrates the VCO.  That is why MUXout stays on lock detect and the firmware does
 * not use register read-back.  The SYSREF delay lives in R73/R74, which can be written while running. */
#include "lmx2572.h"
#include "board.h"
#include "config.h"
#include "gen/lmx2572_regs.h"

static pll_state_t state;
static uint32_t t_state;            /* when the current state began */
static uint32_t t_level;            /* when MUXout last changed */
static int muxout_last;
static int locked;
static int ready;
static int plan;                    /* index into lmx2572_plans */
static int autodetect;
static int tries_in_cycle;
static int plan_has_locked;          /* the current plan has locked since it was chosen */
static int same_plan_tries;
static uint16_t delay_step = LMX2572_SYSREF_DELAY_DEFAULT;
static uint16_t losses;
static uint32_t programs;
static int pending_program;
static int sync_high;
static uint32_t t_sync;

/* the next plan after `from`, in table order, whose reference autodetect tries (config.h PLL_AUTO_REFS) */
static const uint32_t auto_refs[] = PLL_AUTO_REFS;
#define N_AUTO_REFS ((int)(sizeof auto_refs / sizeof auto_refs[0]))
static int next_auto_plan(int from)
{
    for (int k = 1; k <= LMX2572_NUM_PLANS; k++) {
        int i = (from + k) % LMX2572_NUM_PLANS;
        for (int a = 0; a < N_AUTO_REFS; a++)
            if (lmx2572_plans[i].ref_hz == auto_refs[a])
                return i;
    }
    return from;
}

int pll_has_plan(uint32_t ref_hz)
{
    for (int i = 0; i < LMX2572_NUM_PLANS; i++)
        if (lmx2572_plans[i].ref_hz == ref_hz)
            return 1;
    return 0;
}

static int plan_for(uint32_t ref_hz)
{
    for (int i = 0; i < LMX2572_NUM_PLANS; i++)
        if (lmx2572_plans[i].ref_hz == ref_hz)
            return i;
    return 0;
}

void lmx2572_delay_dacs(uint16_t s, uint8_t d[4])
{
    /* Table 140: two neighbouring counters, summing to 63, hand over one count a step; the rows the table lists
     * (0, 36, 37, 99, 100, 162, 163, 200) are the corners of these four segments */
    if (s > LMX2572_SYSREF_DELAY_MAX)
        s = LMX2572_SYSREF_DELAY_MAX;
    d[0] = d[1] = d[2] = d[3] = 0;
    if (s <= 36) {
        d[0] = (uint8_t)(36 - s);
        d[1] = (uint8_t)(27 + s);
    } else if (s <= 99) {
        d[1] = (uint8_t)(63 - (s - 36));
        d[2] = (uint8_t)(s - 36);
    } else if (s <= 162) {
        d[2] = (uint8_t)(63 - (s - 99));
        d[3] = (uint8_t)(s - 99);
    } else {
        d[0] = (uint8_t)(s - 162);
        d[3] = (uint8_t)(63 - (s - 162));
    }
}

void lmx2572_delay_regs(uint16_t step, uint16_t *r73, uint16_t *r74)
{
    uint8_t d[4];
    lmx2572_delay_dacs(step, d);
    *r73 = (uint16_t)((d[1] << 6) | d[0]);          /* R73: JESD_DAC2_CTRL[11:6], JESD_DAC1_CTRL[5:0] (Table 81) */
    *r74 = (uint16_t)((d[3] << 6) | d[2]);          /* R74: SYSREF_PULSE_CNT[15:12] = 0, DAC4[11:6], DAC3[5:0] (82) */
}

static void send_word(uint32_t w)
{
    uint8_t b[3] = { (uint8_t)(w >> 16), (uint8_t)(w >> 8), (uint8_t)w };
    hw_pin_write(PIN_PLL_CSB, 0);
    hw_spi_write(b, 3);
    hw_pin_write(PIN_PLL_CSB, 1);
}

static void send_delay(void)
{
    uint16_t r73, r74;
    lmx2572_delay_regs(delay_step, &r73, &r74);
    send_word(((uint32_t)LMX2572_REG_JESD34 << 16) | r74);
    send_word(((uint32_t)LMX2572_REG_JESD12 << 16) | r73);
}

static void go(pll_state_t s, uint32_t now)
{
    state = s;
    t_state = now;
}

static void program(uint32_t now)
{
    const lmx2572_plan_t *p = &lmx2572_plans[plan];
    uint16_t r73, r74;
    lmx2572_delay_regs(delay_step, &r73, &r74);
    hw_pin_write(PIN_PLL_SYSREFREQ, 0);
    ready = 0;
    locked = 0;
    for (int i = 0; i < LMX2572_SEQ_LEN; i++) {
        uint32_t w = p->seq[i];
        uint32_t reg = (w >> 16) & 0x7F;
        if (reg == LMX2572_REG_JESD12)
            w = (reg << 16) | r73;
        else if (reg == LMX2572_REG_JESD34)
            w = (reg << 16) | r74;
        send_word(w);
    }
    programs++;
    pending_program = 0;
    muxout_last = hw_pll_muxout();
    t_level = now;
    go(PLL_WAIT_LOCK, now);
}

static void power_off(uint32_t now)
{
    hw_pin_write(PIN_PLL_SYSREFREQ, 0);
    hw_pin_write(PIN_PLL_SYNC, 0);
    hw_spi_enable(0);
    hw_pin_write(PIN_PLL_CE, 0);
    locked = ready = 0;
    go(PLL_OFF, now);
}

void pll_init(void)
{
    state = PLL_OFF;
    plan = plan_for(REF_HZ_DEFAULT);
    autodetect = 1;
    tries_in_cycle = 0;
    plan_has_locked = 0;
    same_plan_tries = 0;
    losses = 0;
    programs = 0;
    pending_program = 1;
    locked = ready = 0;
    sync_high = 0;
}

void pll_request(uint32_t ref_hz, int autodet)
{
    if (plan_for(ref_hz) != plan)
        plan_has_locked = 0;
    plan = plan_for(ref_hz);
    same_plan_tries = 0;
    autodetect = autodet;
    tries_in_cycle = 0;
    pending_program = 1;
}

void pll_set_sysref_delay(uint16_t step)
{
    if (step > LMX2572_SYSREF_DELAY_MAX)
        step = LMX2572_SYSREF_DELAY_MAX;
    delay_step = step;
    if (state == PLL_WAIT_LOCK || state == PLL_SYSREF_WAIT || state == PLL_RUNNING || state == PLL_UNLOCKED)
        send_delay();
}

void pll_sync_pulse(void)
{
    if (state != PLL_OFF && state != PLL_CE_WAIT) {
        hw_pin_write(PIN_PLL_SYNC, 1);
        sync_high = 1;
        t_sync = hw_millis();
    }
}

void pll_poll(uint32_t now, int rail_ok)
{
    if (sync_high && now - t_sync >= PLL_SYNC_PULSE_MS) {
        hw_pin_write(PIN_PLL_SYNC, 0);
        sync_high = 0;
    }
    if (!rail_ok) {
        if (state != PLL_OFF)
            power_off(now);
        pending_program = 1;
        return;
    }
    /* debounce MUXout */
    int m = hw_pll_muxout();
    if (m != muxout_last) {
        muxout_last = m;
        t_level = now;
    }
    uint32_t held = now - t_level;

    switch (state) {
    case PLL_OFF:
        hw_pin_write(PIN_PLL_CSB, 1);
        hw_spi_enable(1);
        hw_pin_write(PIN_PLL_CE, 1);
        go(PLL_CE_WAIT, now);
        break;
    case PLL_CE_WAIT:
        if (now - t_state >= PLL_CE_WAIT_MS)
            program(now);                               /* starts with R0, RESET = 1 */
        break;
    case PLL_WAIT_LOCK:
        if (pending_program) {
            program(now);
        } else if (m && held >= PLL_LOCK_DEBOUNCE_MS) {
            locked = 1;
            tries_in_cycle = 0;
            same_plan_tries = 0;
            plan_has_locked = 1;
            go(PLL_SYSREF_WAIT, now);
        } else if (now - t_state >= PLL_LOCK_TIMEOUT_MS) {
            /* autodetect moves to the next plan, except that a plan which has locked (the reference was there and
             * then went away) gets PLL_SAME_PLAN_TRIES more attempts first */
            if (autodetect && (!plan_has_locked || ++same_plan_tries >= PLL_SAME_PLAN_TRIES)) {
                plan = next_auto_plan(plan);
                plan_has_locked = 0;
                same_plan_tries = 0;
                tries_in_cycle++;
            }
            go(PLL_RETRY_WAIT, now);
        }
        break;
    case PLL_RETRY_WAIT:
        /* after a whole cycle of plans without lock (or between retries of one plan), wait before trying again */
        if (pending_program || now - t_state >= ((tries_in_cycle >= N_AUTO_REFS || !autodetect) ? 1000u : 1u)) {
            if (tries_in_cycle >= N_AUTO_REFS)
                tries_in_cycle = 0;
            program(now);
        }
        break;
    case PLL_SYSREF_WAIT:
        if (pending_program) {
            program(now);
        } else if (!m && held >= PLL_UNLOCK_DEBOUNCE_MS) {
            locked = 0;
            go(PLL_WAIT_LOCK, now);
        } else if (now - t_state >= PLL_SYSREFREQ_DELAY_MS) {
            hw_pin_write(PIN_PLL_SYSREFREQ, 1);
            ready = 1;
            go(PLL_RUNNING, now);
        }
        break;
    case PLL_RUNNING:
        if (pending_program) {
            program(now);
        } else if (!m && held >= PLL_UNLOCK_DEBOUNCE_MS) {
            locked = 0;
            losses++;
            go(PLL_UNLOCKED, now);
        }
        break;
    case PLL_UNLOCKED:
        if (pending_program) {
            program(now);
        } else if (m && held >= PLL_LOCK_DEBOUNCE_MS) {
            locked = 1;
            go(PLL_RUNNING, now);
        } else if (now - t_state >= PLL_RELOCK_WAIT_MS) {
            program(now);
        }
        break;
    }
}

int pll_locked(void) { return locked; }
int pll_ready(void) { return ready; }
uint32_t pll_ref_hz(void) { return lmx2572_plans[plan].ref_hz; }
uint16_t pll_lock_losses(void) { return losses; }
pll_state_t pll_state(void) { return state; }
int pll_plan_index(void) { return plan; }
uint32_t pll_program_count(void) { return programs; }
