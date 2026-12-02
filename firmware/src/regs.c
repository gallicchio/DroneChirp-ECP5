/* regs.c - the board's register file (regs.h: the pod's map at 0x000-0x0FF, DroneChirp-ECP5's block at 0x100-0x1FF).
 *
 * The host's bytes are staged during a write transaction and committed at its STOP, in the I2C interrupt: each
 * register the write touched is assembled from the staged bytes over its current value, checked, and either
 * stored (raising an event for the main loop, which does the slow part: SPI, PWM, flash) or rejected whole and
 * counted.  The main loop changes the read-only registers with interrupts masked for the few instructions it
 * takes, and the slave copies a read's first 32 bytes when the read starts, so no multi-byte value is ever torn. */
#include <string.h>
#include "regs.h"
#include "board.h"
#include "config.h"
#include "gen/lmx2572_regs.h"
#include "heater.h"
#include "sensors.h"

static uint8_t img[REGS_SIZE];
static uint8_t stage[REGS_SIZE];
static uint8_t stage_mask[REGS_SIZE / 8];
static uint8_t stage_any;
static volatile uint32_t events;
static volatile uint16_t alert_clear;
static volatile uint16_t bad_writes;
static volatile uint32_t host_ref_hz;    /* REF_HZ as the host wrote it (the main loop also writes REF_HZ) */

static inline uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline uint32_t rd32(const uint8_t *p) { return (uint32_t)rd16(p) | ((uint32_t)rd16(p + 2) << 16); }
static inline void wr16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void wr32(uint8_t *p, uint32_t v) { wr16(p, (uint16_t)v); wr16(p + 2, (uint16_t)(v >> 16)); }

uint32_t regs_lock(void) { return hw_irq_save(); }

/* CRC-16/CCITT-FALSE, the CAL block's (it was the SYZYGY DNA header's, DNA spec Figure 4; dna.c is gone) */
uint16_t crc16_ccitt(const uint8_t *p, unsigned n)
{
    uint16_t crc = 0xFFFF;
    while (n--) {
        uint16_t x = (uint16_t)((crc >> 8) ^ *p++);
        x ^= x >> 4;
        crc = (uint16_t)((crc << 8) ^ (x << 12) ^ (x << 5) ^ x);
    }
    return crc;
}
void regs_unlock(uint32_t s) { hw_irq_restore(s); }

static void cal_defaults(uint8_t *c)
{
    memset(c, 0xFF, CAL_LEN);
    wr16(c + CAL_MAGIC_OFF, CAL_MAGIC);
    for (int ch = 0; ch < 2; ch++) {
        wr16(c + CAL_DET_INTERCEPT(ch), (uint16_t)(int16_t)DET_INTERCEPT_CDBM);
        wr16(c + CAL_DET_SLOPE(ch), DET_SLOPE_UV_PER_DB);
    }
    for (int k = 0; k < 4; k++)
        wr16(c + CAL_TEMP_OFFSET(k), 0);
    for (int k = 0; k < HEATER_N; k++)
        wr16(c + CAL_HEATER_FS_MA(k), HEATER_FS_MA_AT_3V3);
    wr16(c + CAL_HEAT_AUTO, 0);                     /* the heaters wait for a command */
    wr16(c + CAL_SETPOINT, SETPOINT_DEFAULT_C100);  /* (CAL_AT_SETPOINT stays FFFFh: no calibration recorded) */
    wr16(c + CAL_WDT_ARM, 0);                       /* the FPGA's watchdog off until bring-up arms it */
    for (int k = 0; k < 2; k++) {                   /* the slow ADC's detectors: the ADL5904's defaults too */
        wr16(c + SENS_CAL_DET_INTERCEPT(k), (uint16_t)(int16_t)DET_INTERCEPT_CDBM);
        wr16(c + SENS_CAL_DET_SLOPE(k), DET_SLOPE_UV_PER_DB);
    }
    uint16_t crc = crc16_ccitt(c, CAL_CRC_OFF);
    c[CAL_CRC_OFF] = (uint8_t)(crc >> 8);
    c[CAL_CRC_OFF + 1] = (uint8_t)crc;
}

void regs_init(void)
{
    memset(img, 0, sizeof img);
    memset(stage_mask, 0, sizeof stage_mask);
    stage_any = 0;
    events = 0;
    alert_clear = 0;
    bad_writes = 0;
    wr32(img + REG_ID, POD_ID);
    wr16(img + REG_VERSION, (FW_VERSION_MAJOR << 8) | FW_VERSION_MINOR);
    wr16(img + REG_CONTROL, CONTROL_DEFAULT);
    wr32(img + REG_REF_HZ, REF_HZ_DEFAULT);
    wr16(img + REG_SYSREF_DELAY, LMX2572_SYSREF_DELAY_DEFAULT);
    wr16(img + REG_ATTEN_A, 127);
    wr16(img + REG_ATTEN_B, 127);
    wr16(img + REG_SETPOINT, SETPOINT_DEFAULT_C100);
    wr16(img + REG_HEATER_MAX_MW, HEATER_MAX_MW_DEFAULT);
    wr16(img + REG_HEATER_GAIN_PCT, 100);
    wr16(img + REG_REF_FILT, 3);                     /* automatic; FILTA high (its pull-up), FILTB strapped high */
    wr16(img + REG_BAND, BAND_DEFAULT);              /* A on row C, B on row D, where their pulls hold them */
    wr16(img + REG_BAND_DRIVEN, BAND_DEFAULT);
    wr16(img + REG_CC_MV, MON_NA);                   /* U1204 (the CC lines' ADC) not read yet */
    wr16(img + REG_CC_MV + 2, MON_NA);
    cal_defaults(img + REG_CAL);
}

uint8_t regs_read_live(uint16_t off) { return off < REGS_SIZE ? img[off] : 0xFF; }

void regs_stage(uint16_t off, uint8_t b)
{
    if (off >= REGS_SIZE)
        return;
    stage[off] = b;
    stage_mask[off >> 3] |= (uint8_t)(1u << (off & 7));
    stage_any = 1;
}

static int staged_at(uint16_t off) { return (stage_mask[off >> 3] >> (off & 7)) & 1; }

static int touched(uint16_t off, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++)
        if (staged_at((uint16_t)(off + i)))
            return 1;
    return 0;
}

/* the register's value with the staged bytes laid over the current ones */
static uint32_t merged(uint16_t off, uint8_t n)
{
    uint32_t v = 0;
    for (uint8_t i = 0; i < n; i++) {
        uint16_t o = (uint16_t)(off + i);
        v |= (uint32_t)(staged_at(o) ? stage[o] : img[o]) << (8 * i);
    }
    return v;
}

static void clear_stage(uint16_t off, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++) {
        uint16_t o = (uint16_t)(off + i);
        stage_mask[o >> 3] &= (uint8_t)~(1u << (o & 7));
    }
}

static int ref_hz_ok(uint32_t hz)
{
    for (int i = 0; i < LMX2572_NUM_PLANS; i++)
        if (lmx2572_plans[i].ref_hz == hz)
            return 1;
    return 0;
}

void regs_commit(void)
{
    uint32_t ev = 0, v;
    if (!stage_any)
        return;
    if (touched(REG_CONTROL, 2)) {
        v = merged(REG_CONTROL, 2);
        if (v & ~CONTROL_WRITABLE)
            bad_writes++;
        wr16(img + REG_CONTROL, (uint16_t)(v & CONTROL_WRITABLE));
        ev |= EV_CONTROL;
        clear_stage(REG_CONTROL, 2);
    }
    if (touched(REG_REF_HZ, 4)) {
        v = merged(REG_REF_HZ, 4);
        if (ref_hz_ok(v)) {
            wr32(img + REG_REF_HZ, v);
            host_ref_hz = v;
            ev |= EV_REF_HZ;
        } else {
            bad_writes++;
        }
        clear_stage(REG_REF_HZ, 4);
    }
    if (touched(REG_SYSREF_DELAY, 2)) {
        v = merged(REG_SYSREF_DELAY, 2);
        if (v <= LMX2572_SYSREF_DELAY_MAX) {
            wr16(img + REG_SYSREF_DELAY, (uint16_t)v);
            ev |= EV_SYSREF_DELAY;
        } else {
            bad_writes++;
        }
        clear_stage(REG_SYSREF_DELAY, 2);
    }
    for (int ch = 0; ch < 2; ch++) {
        uint16_t off = (uint16_t)(REG_ATTEN_A + 2 * ch);
        if (touched(off, 2)) {
            v = merged(off, 2);
            if (v <= 127) {
                wr16(img + off, (uint16_t)v);
                ev |= ch ? EV_ATTEN_B : EV_ATTEN_A;
            } else {
                bad_writes++;
            }
            clear_stage(off, 2);
        }
    }
    if (touched(REG_SETPOINT, 2)) {
        /* inside the limits, and only with the outputs off (config.h): CONTROL as this same write may have left it */
        v = merged(REG_SETPOINT, 2);
        if ((int16_t)v >= SETPOINT_MIN_C100 && (int16_t)v <= SETPOINT_MAX_C100 &&
            !(rd16(img + REG_CONTROL) & CTL_OUTPUT_EN)) {
            if (v != rd16(img + REG_SETPOINT))
                ev |= EV_SETPOINT;
            wr16(img + REG_SETPOINT, (uint16_t)v);
        } else {
            bad_writes++;
        }
        clear_stage(REG_SETPOINT, 2);
    }
    if (touched(REG_HEATER_MAX_MW, 2)) {
        v = merged(REG_HEATER_MAX_MW, 2);
        if (v <= HEATER_MAX_MW_LIMIT) {
            wr16(img + REG_HEATER_MAX_MW, (uint16_t)v);
            ev |= EV_HEATER_CFG;
        } else {
            bad_writes++;
        }
        clear_stage(REG_HEATER_MAX_MW, 2);
    }
    if (touched(REG_HEATER_GAIN_PCT, 2)) {
        v = merged(REG_HEATER_GAIN_PCT, 2);
        if (v >= 10 && v <= 400) {
            wr16(img + REG_HEATER_GAIN_PCT, (uint16_t)v);
            ev |= EV_HEATER_CFG;
        } else {
            bad_writes++;
        }
        clear_stage(REG_HEATER_GAIN_PCT, 2);
    }
    if (touched(REG_ALERT_LATCH, 2)) {
        alert_clear |= (uint16_t)merged(REG_ALERT_LATCH, 2);     /* write 1 to clear */
        ev |= EV_ALERT_CLEAR;
        clear_stage(REG_ALERT_LATCH, 2);
    }
    if (touched(REG_REF_FILT, 2)) {
        v = merged(REG_REF_FILT, 2);
        if (v & ~(REF_FILT_MANUAL | 3u)) {
            bad_writes++;
        } else {
            wr16(img + REG_REF_FILT, (uint16_t)(v | REF_FILT_FILTB));   /* FILTB is strapped high: bit 1 stays 1 */
            ev |= EV_REF_FILT;
        }
        clear_stage(REG_REF_FILT, 2);
    }
    if (touched(REG_BAND, 2)) {                      /* applied by the main loop's band_apply(), muted */
        /* BAND_DRIVEN (0x5C) is read-only: bytes written there stay staged and count below */
        v = merged(REG_BAND, 2);
        if (v & ~BAND_WRITABLE)
            bad_writes++;
        wr16(img + REG_BAND, (uint16_t)(v & BAND_WRITABLE));
        clear_stage(REG_BAND, 2);
    }
    if (touched(REG_BOOT_KEY, 2)) {
        uint32_t key = merged(REG_BOOT_KEY, 2);
        if (key == BOOT_KEY_VALUE)
            ev |= EV_BOOTLOADER;
        else if (key == KEY_WDT_TEST)
            ev |= EV_WDT_TEST;
        else if (key == KEY_IDENTIFY)
            ev |= EV_IDENTIFY;
        else
            bad_writes++;
        clear_stage(REG_BOOT_KEY, 2);
    }
    for (unsigned o = REG_CAL; o < REG_CAL + CAL_LEN; o++) {
        if (staged_at((uint16_t)o)) {
            img[o] = stage[o];
            ev |= EV_CAL;
        }
    }
    for (unsigned i = 0; i < REGS_SIZE / 8; i++) {   /* anything still staged outside the CAL block is read-only */
        if (i >= REG_CAL / 8 && i < (REG_CAL + CAL_LEN) / 8)
            continue;
        if (stage_mask[i]) {
            for (int b = 0; b < 8; b++)
                if (stage_mask[i] & (1u << b))
                    bad_writes++;
        }
    }
    memset(stage_mask, 0, sizeof stage_mask);
    stage_any = 0;
    events |= ev;
}

void regs_discard(void)
{
    memset(stage_mask, 0, sizeof stage_mask);
    stage_any = 0;
}

uint16_t regs_get16(uint16_t off)
{
    uint32_t s = hw_irq_save();
    uint16_t v = rd16(img + off);
    hw_irq_restore(s);
    return v;
}

uint32_t regs_get32(uint16_t off)
{
    uint32_t s = hw_irq_save();
    uint32_t v = rd32(img + off);
    hw_irq_restore(s);
    return v;
}

void regs_set16(uint16_t off, uint16_t v)
{
    uint32_t s = hw_irq_save();
    wr16(img + off, v);
    hw_irq_restore(s);
}

void regs_set32(uint16_t off, uint32_t v)
{
    uint32_t s = hw_irq_save();
    wr32(img + off, v);
    hw_irq_restore(s);
}

void regs_clear16(uint16_t off, uint16_t bits)
{
    uint32_t s = hw_irq_save();
    wr16(img + off, (uint16_t)(rd16(img + off) & ~bits));
    hw_irq_restore(s);
}

uint32_t regs_take_events(uint16_t *alert_clear_bits)
{
    uint32_t s = hw_irq_save();
    uint32_t e = events;
    events = 0;
    if (alert_clear_bits)
        *alert_clear_bits = alert_clear;
    alert_clear = 0;
    wr16(img + REG_BAD_WRITES, bad_writes);
    hw_irq_restore(s);
    return e;
}

uint16_t regs_bad_writes(void) { return bad_writes; }

uint32_t regs_host_ref_hz(void) { return host_ref_hz; }

const uint8_t *regs_cal(void) { return img + REG_CAL; }

void regs_cal_load(const uint8_t *cal)
{
    uint32_t s = hw_irq_save();
    memcpy(img + REG_CAL, cal, CAL_LEN);
    hw_irq_restore(s);
}
