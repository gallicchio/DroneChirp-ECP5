/* adc16.c - the ADS112C04s on the sensors' bus, without blocking (adc16.h).  The same file on DroneChirp-ECP5 and
 * DroneChirp-TXR; sensors_config.h has each board's converters and channel table, and a board without SENS_ADC16
 * compiles nothing here.
 *
 * A scan converts every channel once, each converter working through its own rows in table order, the converters side
 * by side (a conversion is 50 ms of waiting, with the bus free).  One channel, from the data sheet (TI SBAS894A):
 *   1. one write frame of five WREGs (8.5.3.7: 0100 rrxx, then the byte): register 2 with DCNT = 0, registers 0 and
 *      1, register 2 with DCNT = 1 and CRC16, register 3.  All four registers every time: a reset (power, or the
 *      general call the TMP117s' boot check sends, 8.5.1.6) leaves nothing behind.  Clearing and setting DCNT zeroes
 *      the conversion counter (8.3.12);
 *   2. registers 0 and 1 read back (RREG 0010 rrxx, 8.5.3.6), each with its CRC: I2C does not protect a write, and
 *      a wrong MUX, gain or reference would give a plausible, wrong reading.  Registers 2 and 3 too when the row uses
 *      an excitation current;
 *   3. after the row's settle_ms, START/SYNC (08h): one single-shot conversion at 20 SPS in normal mode (register 1's
 *      reset state; the data sheet's best noise, and its filter's zeros on 50 and 60 Hz);
 *   4. ADC16_CONV_MS later, RDATA (10h) and five bytes: the counter, the code, CRC-16-CCITT (init FFFFh) over those
 *      three (8.3.13).  The counter must be 1: exactly one conversion since step 1.  0 means it has not finished (read
 *      again, ADC16_RETRIES times); anything else, a wrong CRC, or a converter reset meanwhile (no counter and no CRC
 *      in its answer, so the CRC fails) discards the conversion.
 * A discarded conversion ends that converter's scan (its later channels keep no reading), counts in A16_ERRORS and
 * makes the scan a bad one for it: MON_FAIL_COUNT in a row mark it failed (its readings then read "not valid"),
 * MON_RECOVER_COUNT clean ones clear it, as monitor.c and sensors.c do.  Everything is published together when the
 * scan ends.
 *
 * Scaling: against the internal 2.048 V reference a code is 62.5 uV / gain between the inputs.  The supply monitor is
 * (AVDD - AVSS) / 4 at gain 1 whatever register 0 says (8.3.9).  The thermometer's result is 14 bits, left-justified,
 * 0.03125 C a step (8.3.10).  Against a resistor on REFP/REFN a code is that resistor / (gain x 32768). */
#include <string.h>
#include "adc16.h"
#ifdef SENS_ADC16
#include "board.h"
#include "config.h"

#define CMD_START   0x08
#define CMD_RDATA   0x10
#define CMD_RREG(r) (uint8_t)(0x20 | ((r) << 2))
#define CMD_WREG(r) (uint8_t)(0x40 | ((r) << 2))
#define R2_DCNT     0x40
#define R2_CRC16    0x20
#define GAIN_DOWN_ABOVE 30720           /* 15/16 of full scale */
#define GAIN_UP_BELOW   14336           /* 7/16: at twice the gain, 7/8 */
#define ADC16_FIRST_MS  100             /* after the TMP117s' boot check (whose general call resets these chips too) */

_Static_assert(ADC16_N >= 1 && ADC16_N <= ADC16_MAX_DEV, "ADC16_N");
_Static_assert(ADC16_NCH >= 1 && ADC16_NCH <= ADC16_MAX_CH, "ADC16_NCH");

static const uint8_t dev_addr[ADC16_N] = ADC16_ADDRS;
static const adc16_ch_t chtab[ADC16_NCH] = ADC16_CHANNELS;

enum { S_CFG, S_RB0, S_RB1, S_RB2, S_RB3, S_START, S_DATA };
typedef struct {
    uint8_t failed, fails, goods, have, bad;
    int8_t ch;                          /* the row being converted, -1 when this scan's are done */
    uint8_t step, tries;
    uint32_t t_ready;                   /* the step may start from this time */
} adev_t;
typedef struct {
    uint8_t gain;                       /* the gain code the next conversion uses */
    uint8_t used;                       /* ... and the one the last conversion used */
    uint8_t got, over;                  /* this scan: a conversion kept; one at an end of the range */
    uint8_t al_on, al_n;
    int16_t code;
} ach_t;
static adev_t dv[ADC16_N];
static ach_t ch[ADC16_NCH];
static uint8_t img[ADC16_SIZE];
static uint8_t wbuf[10], rbuf[5];
static int started, running, cur, last;
static uint32_t t_scan, scans;
static uint16_t errors, valid, alarm;
static int32_t pub_det[ADC16_SLOTS], pub_rail[ADC16_SLOTS], pub_ntc[ADC16_SLOTS];
static uint8_t have_det, have_rail, have_ntc;

/* ---- the published block ------------------------------------------------------------------------------------ */
static void put16(uint16_t off, uint16_t v)
{
    uint32_t s = hw_irq_save();
    img[off] = (uint8_t)v;
    img[off + 1] = (uint8_t)(v >> 8);
    hw_irq_restore(s);
}

static void put32(uint16_t off, uint32_t v)
{
    uint32_t s = hw_irq_save();
    for (int i = 0; i < 4; i++)
        img[off + i] = (uint8_t)(v >> (8 * i));
    hw_irq_restore(s);
}

uint8_t adc16_read_byte(uint16_t off) { return off < ADC16_SIZE ? img[off] : 0xFF; }
uint32_t adc16_scans(void) { return scans; }
uint16_t adc16_alarm(void) { return alarm; }

uint16_t adc16_faults(void)
{
    uint16_t f = 0;
    for (int d = 0; d < ADC16_N; d++)
        if (dv[d].failed)
            f |= (uint16_t)(1u << d);
    return f;
}

static int pub_get(uint8_t have, const int32_t *arr, int slot, int32_t *out)
{
    if (slot < 0 || slot >= ADC16_SLOTS || !((have >> slot) & 1))
        return 0;
    *out = arr[slot];
    return 1;
}

int adc16_det_mdbm(int slot, int32_t *mdbm) { return pub_get(have_det, pub_det, slot, mdbm); }
int adc16_rail_uv(int slot, int32_t *uv) { return pub_get(have_rail, pub_rail, slot, uv); }
int adc16_ntc_mc(int slot, int32_t *mc) { return pub_get(have_ntc, pub_ntc, slot, mc); }

void adc16_init(void)
{
    memset(dv, 0, sizeof dv);
    memset(ch, 0, sizeof ch);
    memset(img, 0, sizeof img);
    for (int c = 0; c < ADC16_NCH; c++) {
        const adc16_ch_t *t = &chtab[c];
        /* a level starts at its fixed gain; a ranging channel at its lowest, and climbs a step a scan */
        ch[c].gain = ch[c].used = t->gmin;
    }
    for (int d = 0; d < ADC16_N; d++)
        dv[d].ch = -1;
    for (uint16_t o = A16_UV; o < A16_TEMP_C100; o += 4)
        put32(o, A16_NA32);
    for (uint16_t o = A16_TEMP_C100; o < A16_TEMP_C100 + 16; o += 2)
        put16(o, 0x8000u);
    put16(A16_INFO, (uint16_t)(ADC16_N | (ADC16_NCH << 4) | (A16_LAYOUT << 12)));
    started = running = 0;
    cur = 0;
    last = ADC16_N - 1;
    scans = 0;
    errors = valid = alarm = 0;
    have_det = have_rail = have_ntc = 0;
}

/* ---- the chip's CRC: CRC-16-CCITT, x^16 + x^12 + x^5 + 1, initial value FFFFh, MSB first (8.3.13) ------------- */
static uint16_t crc16(const uint8_t *p, unsigned n)
{
    uint16_t c = 0xFFFFu;
    while (n--) {
        c ^= (uint16_t)(*p++ << 8);
        for (int i = 0; i < 8; i++)
            c = (uint16_t)((c & 0x8000u) ? ((unsigned)c << 1) ^ 0x1021u : (unsigned)c << 1);
    }
    return c;
}

/* ---- conversions ---------------------------------------------------------------------------------------------- */
/* ln(x), x > 0, to about 1e-7: x = m 2^e with m in [0.707, 1.414), ln m = 2 atanh((m - 1) / (m + 1)) by its series */
static float ln_f(float x)
{
    int e = 0;
    while (x >= 1.41421356f) { x *= 0.5f; e++; }
    while (x < 0.70710678f) { x *= 2.0f; e--; }
    float s = (x - 1.0f) / (x + 1.0f), s2 = s * s;
    float p = s * (2.0f + s2 * (0.66666667f + s2 * (0.4f + s2 * (0.28571429f + s2 * 0.22222222f))));
    return p + (float)e * 0.69314718f;
}

static int64_t div_round(int64_t a, int64_t b)
{
    if (b < 0) { a = -a; b = -b; }
    return a >= 0 ? (a + b / 2) / b : -((-a + b / 2) / b);
}

static uint16_t cal_u16(const uint8_t *cal, int32_t off)
{
    if (!cal || off < 0 || off > 0x7C)
        return 0xFFFFu;
    return (uint16_t)(cal[off] | (cal[off + 1] << 8));
}

static uint8_t reg0(const adc16_ch_t *t, uint8_t gain)
{
    return (uint8_t)((t->mux << 4) | ((gain & 7) << 1) | (t->bypass ? 1 : 0));
}

static uint8_t reg1(const adc16_ch_t *t)
{
    return (uint8_t)(((t->vref & 3) << 1) | (t->kind == A16K_TEMP ? 1 : 0));   /* 20 SPS, normal, single-shot */
}

static uint8_t reg2(const adc16_ch_t *t) { return (uint8_t)(R2_DCNT | R2_CRC16 | (t->idac & 7)); }

/* a scan's readings, published together.  ok: the channel has a conversion of this scan and its converter is good */
static void publish(const uint8_t *cal)
{
    uint16_t v = 0, over = 0;
    uint8_t hd = 0, hr = 0, hn = 0;
    for (int c = 0; c < ADC16_NCH; c++) {
        const adc16_ch_t *t = &chtab[c];
        const adev_t *d = &dv[t->dev];
        int ok = ch[c].got && d->have && !d->failed;
        int32_t code = ch[c].code;
        int32_t gain = 1 << ch[c].used;
        int64_t nv = (int64_t)code * 62500 / gain;              /* nV between the inputs, internal reference */
        int64_t val = 0;
        int windowed = 1;
        if (ch[c].over)
            over |= (uint16_t)(1u << c);
        img[A16_GAIN + c] = ch[c].used;
        if (ok) {
            v |= (uint16_t)(1u << c);
            put16((uint16_t)(A16_CODE + 2 * c), (uint16_t)code);
        }
        int is_uv = ok && t->vref == ADC16_REF_INT && t->kind != A16K_TEMP && t->kind != A16K_AVDD;
        put32((uint16_t)(A16_UV + 4 * c), is_uv ? (uint32_t)(int32_t)div_round(nv, 1000) : A16_NA32);
        switch (t->kind) {
        case A16K_DET: {
            int32_t icpt = DET_INTERCEPT_CDBM, slope = DET_SLOPE_UV_PER_DB;
            uint16_t ci = cal_u16(cal, t->p0), cs = cal_u16(cal, t->p1);
            if (ci != 0xFFFFu)
                icpt = (int16_t)ci;
            if (cs != 0xFFFFu && cs != 0)
                slope = cs;
            val = div_round(nv, slope) + (int64_t)icpt * 10;        /* nV / (uV/dB) = 0.001 dB */
            if (t->slot < ADC16_SLOTS) {
                put32((uint16_t)(LVL_DET_MDBM + 4 * t->slot), ok ? (uint32_t)(int32_t)val : A16_NA32);
                pub_det[t->slot] = (int32_t)val;
                if (ok) hd |= (uint8_t)(1u << t->slot);
            }
            break;
        }
        case A16K_RAIL:
            val = div_round(nv * t->p0, (int64_t)(t->p1 ? t->p1 : 1) * 1000);
            if (t->slot < ADC16_SLOTS) {
                put32((uint16_t)(LVL_RAIL_UV + 4 * t->slot), ok ? (uint32_t)(int32_t)val : A16_NA32);
                pub_rail[t->slot] = (int32_t)val;
                if (ok) hr |= (uint8_t)(1u << t->slot);
            }
            break;
        case A16K_NTC: {
            /* R = Rref x code / (gain x 32768), in 0.01 ohm; a code of 0 or less is no thermistor (a short) */
            int64_t cohm = div_round((int64_t)t->p0 * 100 * code, (int64_t)gain * 32768);
            int good = ok && code > 0 && t->p1 > 0 && t->p2 > 0;
            if (good) {
                float lr = ln_f((float)cohm / ((float)t->p1 * 100.0f));
                float inv = 1.0f / 298.15f + lr / (float)t->p2;
                float mc = (1.0f / inv - 273.15f) * 1000.0f;
                val = (int64_t)(mc >= 0 ? mc + 0.5f : mc - 0.5f);
            }
            if (t->slot < ADC16_SLOTS) {
                put32((uint16_t)(LVL_NTC_COHM + 4 * t->slot), ok ? (uint32_t)(int32_t)cohm : A16_NA32);
                put32((uint16_t)(LVL_NTC_MC + 4 * t->slot), good ? (uint32_t)(int32_t)val : A16_NA32);
                pub_ntc[t->slot] = (int32_t)val;
                if (good) hn |= (uint8_t)(1u << t->slot);
            }
            windowed = good;
            break;
        }
        case A16K_TEMP: {
            int32_t steps = code >> 2;                              /* 14 bits, left-justified: 0.03125 C each */
            put16((uint16_t)(A16_TEMP_C100 + 2 * t->dev), ok ? (uint16_t)(int16_t)div_round((int64_t)steps * 25, 8)
                                                             : 0x8000u);
            windowed = 0;
            break;
        }
        case A16K_AVDD:
            /* 62.5 uV x 4 a code */
            put16((uint16_t)(A16_AVDD_MV + 2 * t->dev), ok ? (uint16_t)(int16_t)div_round(code, 4) : 0x8000u);
            windowed = 0;
            break;
        default:
            val = div_round(nv, 1000);
            break;
        }
        /* the alarm: only a valid reading moves it (a lost one is A16_VALID's and A16_FAULTS' to tell) */
        if (ok && windowed && t->amin != t->amax) {
            uint8_t out = (uint8_t)(val < t->amin || val > t->amax);
            if (out == ch[c].al_on) {
                ch[c].al_n = 0;
            } else if (++ch[c].al_n >= MON_BAD_CYCLES) {
                ch[c].al_on = out;
                ch[c].al_n = 0;
            }
        }
    }
    uint16_t al = 0;
    for (int c = 0; c < ADC16_NCH; c++)
        if (ch[c].al_on)
            al |= (uint16_t)(1u << c);
    valid = v;
    alarm = al;
    have_det = hd;
    have_rail = hr;
    have_ntc = hn;
    put16(A16_VALID, v);
    put16(A16_OVER, over);
    put16(A16_ALARM, al);
    put16(A16_FAULTS, adc16_faults());
    put16(A16_ERRORS, errors);
    put16(A16_SCANS, (uint16_t)scans);
}

/* ---- the scan --------------------------------------------------------------------------------------------------- */
static int next_row(int d, int after)
{
    for (int c = after + 1; c < ADC16_NCH; c++)
        if (chtab[c].dev == d)
            return c;
    return -1;
}

static void scan_start(uint32_t now)
{
    for (int c = 0; c < ADC16_NCH; c++)
        ch[c].got = ch[c].over = 0;
    for (int d = 0; d < ADC16_N; d++) {
        dv[d].bad = 0;
        dv[d].ch = (int8_t)next_row(d, -1);
        dv[d].step = S_CFG;
        dv[d].tries = 0;
        dv[d].t_ready = now;
    }
    running = 1;
}

static void scan_end(const uint8_t *cal)
{
    for (int d = 0; d < ADC16_N; d++) {
        adev_t *a = &dv[d];
        if (next_row(d, -1) < 0)
            continue;                               /* a converter with no row: never judged */
        if (a->bad) {
            a->goods = 0;
            if (a->fails < 255)
                a->fails++;
            if (a->fails >= MON_FAIL_COUNT)
                a->failed = 1;
        } else {
            a->fails = 0;
            a->have = 1;
            if (a->failed && ++a->goods >= MON_RECOVER_COUNT)
                a->failed = 0;
        }
    }
    running = 0;
    scans++;
    publish(cal);
}

static int scan_over(void)
{
    for (int d = 0; d < ADC16_N; d++)
        if (dv[d].ch >= 0)
            return 0;
    return 1;
}

int adc16_next(uint32_t now, uint8_t *addr7, const uint8_t **w, uint8_t *wn, uint8_t **r, uint8_t *rn)
{
    if (!started) {
        started = 1;
        t_scan = now + ADC16_FIRST_MS;
    }
    if (!running) {
        if ((int32_t)(now - t_scan) < 0)
            return 0;
        t_scan += ADC16_PERIOD_MS;
        if ((int32_t)(now - t_scan) >= 0)
            t_scan = now + ADC16_PERIOD_MS;         /* behind: no catching up in a burst */
        scan_start(now);
    }
    for (int i = 1; i <= ADC16_N; i++) {
        int d = (last + i) % ADC16_N;
        adev_t *a = &dv[d];
        if (a->ch < 0 || (int32_t)(now - a->t_ready) < 0)
            continue;
        const adc16_ch_t *t = &chtab[a->ch];
        uint8_t g = ch[a->ch].gain;
        *addr7 = dev_addr[d];
        *w = wbuf;
        *r = rbuf;
        *rn = 0;
        switch (a->step) {
        case S_CFG:
            wbuf[0] = CMD_WREG(2); wbuf[1] = (uint8_t)(reg2(t) & ~R2_DCNT);
            wbuf[2] = CMD_WREG(0); wbuf[3] = reg0(t, g);
            wbuf[4] = CMD_WREG(1); wbuf[5] = reg1(t);
            wbuf[6] = CMD_WREG(2); wbuf[7] = reg2(t);
            wbuf[8] = CMD_WREG(3); wbuf[9] = t->imux;
            *wn = 10;
            break;
        case S_RB0: case S_RB1: case S_RB2: case S_RB3:
            wbuf[0] = CMD_RREG(a->step - S_RB0);
            *wn = 1;
            *rn = 3;
            break;
        case S_START:
            wbuf[0] = CMD_START;
            *wn = 1;
            break;
        default:
            wbuf[0] = CMD_RDATA;
            *wn = 1;
            *rn = 5;
            break;
        }
        cur = d;
        return 1;
    }
    return 0;
}

/* this converter's scan is over, with a conversion lost */
static void lose(adev_t *a)
{
    if (errors < 0xFFFFu)
        errors++;
    else
        errors = 0;
    a->bad = 1;
    a->ch = -1;
}

void adc16_done(int ok, uint32_t now, const uint8_t *cal)
{
    int d = cur;
    adev_t *a = &dv[d];
    last = d;
    if (!running || a->ch < 0)
        return;
    int c = a->ch;
    const adc16_ch_t *t = &chtab[c];
    uint8_t g = ch[c].gain;
    if (!ok) {
        lose(a);
    } else {
        switch (a->step) {
        case S_CFG:
            a->step = S_RB0;
            break;
        case S_RB0: case S_RB1: case S_RB2: case S_RB3: {
            uint8_t want = a->step == S_RB0 ? reg0(t, g) : a->step == S_RB1 ? reg1(t)
                         : a->step == S_RB2 ? reg2(t) : t->imux;
            uint8_t mask = a->step == S_RB2 ? 0x7F : 0xFF;          /* register 2's bit 7 is DRDY */
            if (crc16(rbuf, 1) != (uint16_t)((rbuf[1] << 8) | rbuf[2]) || ((rbuf[0] ^ want) & mask)) {
                lose(a);
                break;
            }
            /* registers 2 and 3 only where the row uses an excitation current */
            if (a->step == S_RB1 && !t->idac && !t->imux)
                a->step = S_START;
            else
                a->step++;
            if (a->step == S_START)
                a->t_ready = now + t->settle_ms;
            break;
        }
        case S_START:
            a->step = S_DATA;
            a->tries = 0;
            a->t_ready = now + ADC16_CONV_MS;
            break;
        default:
            if (crc16(rbuf, 3) != (uint16_t)((rbuf[3] << 8) | rbuf[4])) {
                lose(a);
                break;
            }
            if (rbuf[0] == 0 && a->tries < ADC16_RETRIES) {     /* not finished yet */
                a->tries++;
                a->t_ready = now + ADC16_RETRY_MS;
                break;
            }
            if (rbuf[0] != 1) {
                lose(a);
                break;
            }
            {
                int16_t code = (int16_t)((rbuf[1] << 8) | rbuf[2]);
                int32_t mag = code < 0 ? -(int32_t)code : code;
                int clip = code == 32767 || code == -32768;
                ch[c].used = g;
                ch[c].over = (uint8_t)clip;
                if (!clip) {
                    ch[c].code = code;
                    ch[c].got = 1;
                }
                if (t->gmin < t->gmax) {
                    if ((clip || mag > GAIN_DOWN_ABOVE) && g > t->gmin)
                        ch[c].gain = (uint8_t)(g - 1);
                    else if (mag < GAIN_UP_BELOW && g < t->gmax)
                        ch[c].gain = (uint8_t)(g + 1);
                }
            }
            a->ch = (int8_t)next_row(d, c);
            a->step = S_CFG;
            a->t_ready = now;
            break;
        }
    }
    if (scan_over())
        scan_end(cal);
}

#endif /* SENS_ADC16 */
