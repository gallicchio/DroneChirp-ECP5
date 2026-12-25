/* tmp117.c - the four TMP117s on I2C2 (0x48-0x4B), without blocking.
 *
 * At boot: the hardware over-temperature cut-off.  Each TMP117's ALERT pin is wire-ORed onto THERM_N, which gates
 * all three heater PWMs (74LVC1G08), so the sensors themselves must hold the limits, in EEPROM, for the cut-off to
 * work while the pMCU is crashed, in reset or in the bootloader.  The firmware:
 *   1. issues a general-call reset (address 0, 0x06; data sheet 7.5.3.1.6) so every sensor reloads its registers
 *      from EEPROM, and waits 3 ms (the POR load takes ~1.5 ms; writes during it are ignored, 7.5.1.1);
 *   2. reads each sensor's Configuration (01h), THigh_Limit (02h) and TLow_Limit (03h) and compares them with
 *      TMP117_CONFIG (continuous conversion, therm mode T/nA = 1, ALERT active low POL = 0, CONV 010, AVG 01),
 *      85.00 C and 80.00 C;
 *   3. for a sensor that differs, follows Figure 7-7: set EUN (04h bit 15), write each wrong register (which
 *      programs its EEPROM cell), wait 7 ms, poll EEPROM_Busy (04h bit 14) until clear, next register;
 *   4. after programming, general-call reset again (this also clears EUN, locking the EEPROM), wait, read back and
 *      verify.
 * The outcome per sensor (TMP117_EE_*) is kept for the TMP117_EEPROM register.  A sensor already right is never
 * written, so the EEPROM wears only when something changed it.
 *
 * Then, every 250 ms: Temp_Result (00h, big-endian, 7.8125 mC per LSB).  A NAK, a bus error or a value outside
 * -40..125 C counts as a failure; TMP117_FAIL_COUNT in a row mark the sensor failed (and its configuration is
 * written again, to the registers only, before the next read); TMP117_RECOVER_COUNT good reads in a row clear it.
 * 8000h, the register's reset value, is "no conversion yet" for the first second after configuration.
 *
 * Before the readings of each cycle one register of one sensor is looked at: Configuration, THigh, TLow of 0x48, then
 * of 0x49 ... (all twelve in 3 s).  A sensor that answers can have stopped measuring (then its last temperature holds
 * the heater on for ever, and its ALERT, which needs conversions too, never comes), and one that restarted from an
 * EEPROM that did not take has 192 C for a limit.  A register that differs is written again and the sensor counts as
 * failed until TMP117_RECOVER_COUNT good reads; so does one whose Data_Ready flag (01h bit 13) is clear in
 * TMP117_STILL_COUNT cycles running, and it is trusted again only when the flag has been seen.  A conversion takes
 * 250 ms, as a cycle does, and a read of the temperature clears the flag too: a conversion that ends between the look
 * and the reading, cycle after cycle, would never be seen, so after a clear flag that sensor's reading is left out.
 * The bus is shared with the telemetry chips (monitor.c) through sensbus.c: an operation waits while they hold it. */
#include "tmp117.h"
#include "board.h"
#include "config.h"
#include "sensbus.h"

#define REG_CONFIG    0x01
#define REG_THIGH     0x02
#define REG_TLOW      0x03
#define REG_EEPROM_UL 0x04
#define EUN           0x8000u
#define EE_BUSY       0x4000u
#define CONFIG_MASK   0x0FFCu       /* MOD, CONV, AVG, T/nA, POL, DR/Alert; not the flags or Soft_Reset */
#define C100_TO_RAW(c) ((uint16_t)(int16_t)((int32_t)(c) * 128 / 100))

typedef struct {
    uint8_t configured, failed, fails, goods, have, still;
    int16_t c100;
    uint32_t t_config;
} sensor_t;

static sensor_t s[TMP117_N];
static int16_t offset_c100[TMP117_N];
static int cur = -1;                /* sensor being read in the cycle, -1 = idle */
static uint8_t op_config, refused, op_pending, op_addr, op_wn, op_rn;
static uint8_t wbuf[3], rbuf[2];
static uint32_t t_cycle;
static uint32_t cycles;
static uint8_t look_bad;                                /* the register looked at last read wrong: it is read again */
static uint8_t look_k, look_ri, look_still, op_look;    /* the register looked at next; cycles without a conversion */
enum { LOOK_NONE, LOOK_READ, LOOK_WRITE };
#define DATA_READY 0x2000u

/* the boot-time EEPROM check */
enum { EE_GCALL, EE_GCALL_WAIT, EE_READ, EE_UNLOCK, EE_WRITE, EE_PROG_WAIT, EE_POLL, EE_DONE };
static const uint8_t ee_reg[3] = { REG_CONFIG, REG_THIGH, REG_TLOW };
static const uint16_t ee_mask[3] = { CONFIG_MASK, 0xFFFFu, 0xFFFFu };
static uint8_t ee_phase, ee_k, ee_ri, ee_pass, ee_busy_op;
static uint8_t ee_need[TMP117_N];   /* bit ri: register ri differs */
static uint8_t ee_absent[TMP117_N];
static uint8_t ee_result[TMP117_N];
static uint16_t ee_got[TMP117_N][3];
static uint32_t ee_t;

uint16_t tmp117_ee_want(int ri)
{
    return ri == 0 ? TMP117_CONFIG
         : ri == 1 ? C100_TO_RAW(HEATER_OVERTEMP_C100) : C100_TO_RAW(HEATER_OVERTEMP_CLEAR_C100);
}

void tmp117_init(void)
{
    for (int k = 0; k < TMP117_N; k++) {
        s[k] = (sensor_t){0};
        offset_c100[k] = 0;
        ee_need[k] = ee_absent[k] = 0;
        ee_result[k] = TMP117_EE_UNCHECKED;
    }
    cur = -1;
    op_pending = refused = 0;
    t_cycle = 0;
    cycles = 0;
    look_k = look_ri = look_still = look_bad = 0;
    op_look = LOOK_NONE;
    ee_phase = EE_GCALL;
    ee_pass = 0;
    ee_busy_op = 0;
}

void tmp117_set_offset(int k, int16_t c100) { offset_c100[k] = c100; }

int16_t tmp117_raw_to_c100(int16_t raw)
{
    int32_t v = (int32_t)raw * 25;          /* 7.8125 mC = 25/32 of 0.01 C */
    return (int16_t)(v >= 0 ? (v + 16) / 32 : -((-v + 16) / 32));
}

/* ---- one I2C operation at a time (sensbus.c: it waits while monitor.c holds the bus) -------------------------- */
static void op_try(uint32_t now)
{
    int r = sb_start(SB_TMP117, op_addr, wbuf, op_wn, op_rn ? rbuf : 0, op_rn, now);
    if (r != SB_TAKEN) {
        op_pending = 0;
        refused = r == SB_REFUSED;
    }
}

static void op_start(uint8_t addr, uint8_t wn, uint8_t rn, uint32_t now)
{
    op_addr = addr;
    op_wn = wn;
    op_rn = rn;
    op_pending = 1;
    refused = 0;
    op_try(now);
}

/* I2CM_BUSY until the operation ends, then I2CM_DONE or I2CM_ERR (sensbus.c times a stuck one out) */
static int op_poll(uint32_t now)
{
    if (refused)
        return I2CM_ERR;
    if (op_pending) {
        op_try(now);
        if (op_pending)
            return I2CM_BUSY;
        if (refused)
            return I2CM_ERR;
    }
    return sb_poll(SB_TMP117, now);
}

static uint16_t rd16(void) { return (uint16_t)((rbuf[0] << 8) | rbuf[1]); }

static void w3(uint8_t reg, uint16_t v)
{
    wbuf[0] = reg;
    wbuf[1] = (uint8_t)(v >> 8);
    wbuf[2] = (uint8_t)v;
}

/* ---- the EEPROM check ------------------------------------------------------------------------------------- */
static int next_needing(int from)
{
    for (int k = from; k < TMP117_N; k++)
        if (ee_need[k] && !ee_absent[k])
            return k;
    return -1;
}

static void ee_start_read(uint32_t now)
{
    wbuf[0] = ee_reg[ee_ri];
    op_start((uint8_t)(TMP117_ADDR0 + ee_k), 1, 2, now);
    ee_busy_op = 1;
}

static void ee_after_reads(void)
{
    if (ee_pass == 0) {
        for (int k = 0; k < TMP117_N; k++)
            ee_result[k] = ee_absent[k] ? TMP117_EE_ABSENT : ee_need[k] ? TMP117_EE_FAILED : TMP117_EE_OK;
        int k = next_needing(0);
        if (k < 0) {
            ee_phase = EE_DONE;
            return;
        }
        ee_k = (uint8_t)k;
        ee_phase = EE_UNLOCK;
    } else {
        for (int k = 0; k < TMP117_N; k++)
            if (ee_result[k] == TMP117_EE_FAILED)   /* the ones that were programmed: did it take? */
                ee_result[k] = (!ee_absent[k] && !ee_need[k]) ? TMP117_EE_PROGRAMMED : TMP117_EE_FAILED;
        ee_phase = EE_DONE;
    }
}

static void ee_next_sensor(void)
{
    int k = next_needing(ee_k + 1);
    if (k >= 0) {
        ee_k = (uint8_t)k;
        ee_phase = EE_UNLOCK;
    } else {
        ee_pass = 1;                        /* reset (locks the EEPROM, reloads the registers), then verify */
        ee_phase = EE_GCALL;
    }
}

static void ee_step(uint32_t now)
{
    if (ee_busy_op) {
        int r = op_poll(now);
        if (r == I2CM_BUSY)
            return;
        ee_busy_op = 0;
        switch (ee_phase) {
        case EE_GCALL:                      /* a NAK only means no sensor answered: carry on */
            ee_t = now;
            ee_phase = EE_GCALL_WAIT;
            return;
        case EE_READ:
            if (r != I2CM_DONE) {
                ee_absent[ee_k] = 1;
                ee_ri = 3;
            } else {
                if (!ee_pass)
                    ee_got[ee_k][ee_ri] = rd16();   /* what the sensor held before any programming */
                if ((rd16() & ee_mask[ee_ri]) != (tmp117_ee_want(ee_ri) & ee_mask[ee_ri]))
                    ee_need[ee_k] |= (uint8_t)(1u << ee_ri);
                ee_ri++;
            }
            if (ee_ri >= 3) {
                ee_ri = 0;
                if (++ee_k >= TMP117_N) {
                    ee_after_reads();
                    return;
                }
            }
            ee_start_read(now);
            return;
        case EE_UNLOCK:
            if (r != I2CM_DONE) {
                ee_absent[ee_k] = 1;        /* gone mid-way: the second general call relocks whatever happened */
                ee_next_sensor();
                return;
            }
            ee_ri = 0;
            ee_phase = EE_WRITE;
            break;
        case EE_WRITE:
            ee_t = now;
            ee_phase = EE_PROG_WAIT;        /* even after an error: wait out any programming before the next write */
            return;
        case EE_POLL:
            if (r == I2CM_DONE && (rd16() & EE_BUSY) && now - ee_t < 100) {
                op_start((uint8_t)(TMP117_ADDR0 + ee_k), 1, 2, now);   /* still programming: ask again */
                ee_busy_op = 1;
                return;
            }
            ee_ri++;
            ee_phase = EE_WRITE;
            break;
        default:
            break;
        }
    }

    switch (ee_phase) {
    case EE_GCALL:
        wbuf[0] = 0x06;                     /* general-call reset: reload every sensor's registers from EEPROM */
        op_start(0x00, 1, 0, now);
        ee_busy_op = 1;
        break;
    case EE_GCALL_WAIT:
        if (now - ee_t >= 3) {
            ee_k = 0;
            ee_ri = 0;
            for (int k = 0; k < TMP117_N; k++) {
                ee_need[k] = 0;
                ee_absent[k] = 0;
            }
            ee_phase = EE_READ;
            ee_start_read(now);
        }
        break;
    case EE_UNLOCK:
        w3(REG_EEPROM_UL, EUN);
        op_start((uint8_t)(TMP117_ADDR0 + ee_k), 3, 0, now);
        ee_busy_op = 1;
        break;
    case EE_WRITE:
        while (ee_ri < 3 && !(ee_need[ee_k] & (1u << ee_ri)))
            ee_ri++;
        if (ee_ri >= 3) {
            ee_next_sensor();
            break;
        }
        w3(ee_reg[ee_ri], tmp117_ee_want(ee_ri));
        op_start((uint8_t)(TMP117_ADDR0 + ee_k), 3, 0, now);
        ee_busy_op = 1;
        break;
    case EE_PROG_WAIT:
        if (now - ee_t >= 8) {              /* "Programming a single location typically takes 7 ms" */
            wbuf[0] = REG_EEPROM_UL;
            op_start((uint8_t)(TMP117_ADDR0 + ee_k), 1, 2, now);
            ee_busy_op = 1;
            ee_phase = EE_POLL;
        }
        break;
    default:
        break;
    }
}

int tmp117_ee_result(int k) { return ee_result[k]; }
int tmp117_ee_done(void) { return ee_phase == EE_DONE; }
uint16_t tmp117_ee_found(int k, int ri) { return ee_got[k][ri]; }

/* ---- the reading cycle ------------------------------------------------------------------------------------ */
static void fail(int k)
{
    if (s[k].fails < 255)
        s[k].fails++;
    s[k].goods = 0;
    if (s[k].fails >= TMP117_FAIL_COUNT) {
        s[k].failed = 1;
        s[k].configured = 0;
    }
}

static void good(int k, int16_t c100)
{
    s[k].fails = 0;
    s[k].c100 = c100;
    s[k].have = 1;
    if (s[k].failed && !s[k].still && ++s[k].goods >= TMP117_RECOVER_COUNT)
        s[k].failed = 0;
}

static void start_read(int k, uint32_t now)
{
    cur = k;
    if (!s[k].configured) {
        op_config = 1;
        w3(REG_CONFIG, TMP117_CONFIG);      /* EEPROM locked: the registers only */
        op_start((uint8_t)(TMP117_ADDR0 + k), 3, 0, now);
    } else {
        op_config = 0;
        wbuf[0] = 0x00;
        op_start((uint8_t)(TMP117_ADDR0 + k), 1, 2, now);
    }
}

static void finish(int k, int result, uint32_t now)
{
    if (result != I2CM_DONE) {
        fail(k);
        return;
    }
    if (op_config) {
        s[k].configured = 1;
        s[k].t_config = now;
        return;
    }
    int16_t raw = (int16_t)rd16();
    if ((uint16_t)raw == 0x8000u && now - s[k].t_config < 1000)
        return;                             /* no conversion yet */
    int16_t c = tmp117_raw_to_c100(raw);
    if (c < TEMP_PLAUSIBLE_MIN_C100 || c > TEMP_PLAUSIBLE_MAX_C100)
        fail(k);
    else
        good(k, (int16_t)(c + offset_c100[k]));
}

/* ---- does it still measure, and with the right limits? ------------------------------------------------------- */
static void look_next(void)
{
    look_still = look_bad = 0;
    if (++look_ri >= 3) {
        look_ri = 0;
        look_k = (uint8_t)((look_k + 1) % TMP117_N);
    }
}

static int look_start(uint32_t now)     /* 1 = a read was started */
{
    if (!s[look_k].configured || !s[look_k].have) {
        look_ri = 2;                        /* not running yet, or failed (its configuration is written then) */
        look_next();
        return 0;
    }
    wbuf[0] = ee_reg[look_ri];
    op_start((uint8_t)(TMP117_ADDR0 + look_k), 1, 2, now);
    op_look = LOOK_READ;
    return 1;
}

static int look_done(int result, uint32_t now)      /* 1 = a write was started */
{
    int was = op_look, k = look_k, ri = look_ri;
    op_look = LOOK_NONE;
    if (was == LOOK_WRITE || result != I2CM_DONE) {
        look_next();                        /* a NAK: the temperature's own read says so */
        return 0;
    }
    uint16_t v = rd16(), want = tmp117_ee_want(ri);
    if ((v & ee_mask[ri]) != (want & ee_mask[ri])) {
        if (!look_bad++)
            return 0;                       /* once: a bit lost on the bus (no checksum); the same register again next cycle */
        look_bad = 0;
        s[k].failed = 1;
        s[k].goods = 0;
        w3(ee_reg[ri], want);               /* EEPROM locked: the register only */
        op_start((uint8_t)(TMP117_ADDR0 + k), 3, 0, now);
        op_look = LOOK_WRITE;
        return 1;
    }
    look_bad = 0;
    if (ri == 0 && (v & DATA_READY))
        s[k].still = 0;
    else if (ri == 0) {
        if (++look_still < TMP117_STILL_COUNT)
            return 0;                       /* the same sensor again in the next cycle */
        s[k].failed = s[k].still = 1;
        s[k].goods = 0;
        s[k].configured = 0;
    }
    look_next();
    return 0;
}

static int read_from(int k, uint32_t now)   /* 1 = the next reading was started, 0 = the cycle is over */
{
    if (look_still && k == look_k)
        k++;                                /* its flag is waited for (above) */
    if (k >= TMP117_N)
        return 0;
    start_read(k, now);
    return 1;
}

int tmp117_poll(uint32_t now)
{
    if (ee_phase != EE_DONE) {
        ee_step(now);
        return 0;
    }
    if (op_look) {
        int r = op_poll(now);
        if (r != I2CM_BUSY && !look_done(r, now))
            read_from(0, now);
        return 0;
    }
    if (cur < 0) {
        if (cycles == 0 || now - t_cycle >= TMP117_PERIOD_MS) {
            t_cycle = now;
            if (!look_start(now))
                start_read(0, now);
        }
        return 0;
    }
    int r = op_poll(now);
    if (r == I2CM_BUSY)
        return 0;
    finish(cur, r, now);
    if (read_from(cur + 1, now))
        return 0;
    cur = -1;
    cycles++;
    return 1;
}

int tmp117_valid(int k) { return s[k].have && !s[k].failed; }
int tmp117_failed(int k) { return s[k].failed; }
int16_t tmp117_c100(int k) { return s[k].c100; }
uint32_t tmp117_cycles(void) { return cycles; }
