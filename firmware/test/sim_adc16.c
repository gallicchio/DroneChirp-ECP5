/* sim_adc16.c - the ADS112C04 model of sim_adc16.h. */
#include <math.h>
#include <string.h>
#include "sim.h"
#include "sim_sensors.h"
#include "sim_adc16.h"
#include "adc16.h"

#ifdef SENS_ADC16
uint32_t sim_a16_conversions[SIM_A16_MAX], sim_a16_frames[SIM_A16_MAX], sim_a16_illegal, sim_a16_pga_bypass_reads;

static const uint8_t a16_addr[ADC16_N] = ADC16_ADDRS;
typedef struct {
    uint8_t reg[4];
    uint8_t cnt, drdy, up;
    int converting;
    uint64_t done_us;
    int16_t result;
    int have_result;
} a16m_t;
static a16m_t m[ADC16_N];

/* Table 12: single-shot conversion times in clocks of 1.024 MHz (normal mode; turbo runs the same counts at 2.048) */
static const uint32_t conv_tclk[2][7] = {
    { 51213, 22805, 11557, 5941, 3141, 1749, 1061 },
    { 51217, 22809, 11561, 5945, 3145, 1753, 1065 },
};

static void a16_reset(a16m_t *a)
{
    memset(a, 0, sizeof *a);
    a->up = 1;
}

void sim_adc16_power_cycle(int dev) { if (dev >= 0 && dev < ADC16_N) a16_reset(&m[dev]); }
uint8_t sim_adc16_reg(int dev, int reg) { return m[dev].reg[reg & 3]; }
int sim_adc16_converting(int dev) { return m[dev].converting && sim_us < m[dev].done_us; }

void sim_adc16_reset(void)
{
    for (int d = 0; d < ADC16_N; d++)
        a16_reset(&m[d]);
    memset(sim_a16_conversions, 0, sizeof sim_a16_conversions);
    memset(sim_a16_frames, 0, sizeof sim_a16_frames);
    sim_a16_illegal = sim_a16_pga_bypass_reads = 0;
}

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

/* the conversion's code for these registers and the pins as they are now; legal 0 counts a breach of the rules */
static int a16_convert(int dev, uint8_t r0, uint8_t r1, int count)
{
    sim_a16_pins_t p;
    sim_adc16_pins(dev, &p);
    if (r1 & 1) {                                           /* the thermometer: 14 bits, left-justified */
        long steps = lround(p.temp_c / 0.03125);
        return (int)(int16_t)((uint16_t)steps << 2);
    }
    unsigned mux = r0 >> 4, gcode = (r0 >> 1) & 7, bypass = r0 & 1;
    double gain = (double)(1u << gcode), ref = 2048.0, vin = 0.0;
    static const int8_t pos[12] = { 0, 0, 0, 1, 1, 1, 2, 3, 0, 1, 2, 3 };
    static const int8_t neg[12] = { 1, 2, 3, 0, 2, 3, 3, 2, -1, -1, -1, -1 };
    unsigned vref = (r1 >> 1) & 3;
    if (vref == 1) {
        ref = p.refp_mv - p.refn_mv;
        if (ref < 750.0 && count)
            sim_a16_illegal++;                              /* Table: VREF at least 0.75 V */
    } else if (vref >= 2) {
        ref = p.avdd_mv;
    }
    if (mux <= 11) {
        vin = p.ain_mv[pos[mux]] - (neg[mux] >= 0 ? p.ain_mv[neg[mux]] : 0.0);
        if (neg[mux] < 0) {
            /* against AVSS: the PGA must be off, and then only gains 1, 2 and 4 exist (Table 19) */
            if ((!bypass || gcode > 2) && count)
                sim_a16_illegal++;
            else if (count)
                sim_a16_pga_bypass_reads++;
        }
    } else if (mux == 12) {
        vin = (p.refp_mv - p.refn_mv) / 4.0; gain = 1.0; ref = 2048.0;
    } else if (mux == 13) {
        vin = p.avdd_mv / 4.0; gain = 1.0; ref = 2048.0;    /* 8.3.9: gain 1 and the internal reference, always */
    } else if (mux == 14) {
        vin = 0.0;
    } else if (count) {
        sim_a16_illegal++;                                  /* 1111: reserved */
    }
    if (ref <= 0.0)
        return vin >= 0.0 ? 32767 : -32768;
    double code = floor(vin * gain / ref * 32768.0 + 0.5);
    return code > 32767.0 ? 32767 : code < -32768.0 ? -32768 : (int)code;
}

int sim_adc16_code(int dev, uint8_t reg0, uint8_t reg1) { return a16_convert(dev, reg0, reg1, 0); }

/* a conversion that has run its time ends: its result, the counter, DRDY */
static void a16_update(int dev)
{
    a16m_t *a = &m[dev];
    if (!a->converting || sim_us < a->done_us || senv.a16_stuck[dev])
        return;
    a->converting = 0;
    a->result = (int16_t)a16_convert(dev, a->reg[0], a->reg[1], 1);
    a->have_result = 1;
    a->drdy = 1;
    if (a->reg[2] & 0x40)
        a->cnt++;
    sim_a16_conversions[dev]++;
}

static void a16_start(int dev)
{
    a16m_t *a = &m[dev];
    unsigned dr = a->reg[1] >> 5, turbo = (a->reg[1] >> 4) & 1;
    if (dr > 6) {
        sim_a16_illegal++;
        dr = 6;
    }
    double us = conv_tclk[turbo][dr] / (turbo ? 2.048 : 1.024) * (1.0 + senv.a16_osc);
    a->converting = 1;
    a->done_us = sim_us + (uint64_t)ceil(us);
}

/* integrity bytes after n bytes of output at out (8.3.13): how many were added */
static int a16_integrity(const a16m_t *a, uint8_t *out, int n)
{
    unsigned mode = (a->reg[2] >> 4) & 3;
    if (mode == 1) {
        for (int i = 0; i < n; i++)
            out[n + i] = (uint8_t)~out[i];
        return n;
    }
    if (mode == 2) {
        uint16_t c = crc16(out, (unsigned)n);
        out[n] = (uint8_t)(c >> 8);
        out[n + 1] = (uint8_t)c;
        return 2;
    }
    return 0;
}

int sim_adc16_access(uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn, int *state)
{
    int dev = -1;
    for (int d = 0; d < ADC16_N; d++)
        if (addr7 == a16_addr[d])
            dev = d;
    if (dev < 0)
        return 0;
    a16m_t *a = &m[dev];
    sim_a16_pins_t p;
    sim_adc16_pins(dev, &p);
    if (p.avdd_mv < 2000.0) {                               /* unpowered: no answer, and a reset when it returns */
        a->up = 0;
        *state = I2CM_ERR;
        return 1;
    }
    if (!a->up)
        a16_reset(a);
    if (senv.nak[SIM_S_A16 + dev]) {
        *state = I2CM_ERR;
        return 1;
    }
    sim_a16_frames[dev]++;
    a16_update(dev);
    uint8_t out[8];
    int on = 0;
    for (int i = 0; i < wn; ) {
        uint8_t c = w[i++];
        if ((c & 0xF0) == 0x40) {                           /* WREG rr, then its byte */
            unsigned rr = (c >> 2) & 3;
            if (i >= wn) {
                sim_a16_illegal++;
                break;
            }
            uint8_t v = w[i++];
            if (rr == 0 && senv.a16_wr_flip[dev]) {         /* a write that lands wrong, once: another input */
                senv.a16_wr_flip[dev] = 0;
                v ^= 0x10;
            }
            if (rr == 2) {
                if ((v & 0x40) && !(a->reg[2] & 0x40))
                    a->cnt = 0;                             /* DCNT 0 -> 1 zeroes the counter */
                v &= 0x7F;
            }
            if (rr == 3)
                v &= 0xFC;
            if (a->converting) {
                sim_a16_illegal++;                          /* a register changed under a conversion */
                a->reg[rr] = v;
                a16_start(dev);                             /* 8.5.3.7: the conversion restarts */
            } else {
                a->reg[rr] = v;
            }
        } else if ((c & 0xF0) == 0x20) {                    /* RREG rr */
            unsigned rr = (c >> 2) & 3;
            out[0] = (uint8_t)(a->reg[rr] | (rr == 2 && a->drdy ? 0x80 : 0));
            on = 1 + a16_integrity(a, out, 1);
        } else if ((c & 0xF0) == 0x10) {                    /* RDATA */
            int n = 0;
            if (a->reg[2] & 0x40)
                out[n++] = a->cnt;
            out[n++] = (uint8_t)((uint16_t)a->result >> 8);
            out[n++] = (uint8_t)a->result;
            n += a16_integrity(a, out, n);
            if (senv.a16_bad_crc[dev] && a->have_result && !a->converting) {
                senv.a16_bad_crc[dev]--;                    /* a bit lost on the way: the code's bit 12 */
                out[(a->reg[2] & 0x40) ? 1 : 0] ^= 0x10;
            }
            on = n;
            a->drdy = 0;
        } else if ((c & 0xFE) == 0x08) {                    /* START/SYNC */
            if (a->converting)
                sim_a16_illegal++;
            a16_start(dev);
        } else if ((c & 0xFE) == 0x06) {                    /* RESET */
            a16_reset(a);
        } else if ((c & 0xFE) == 0x02) {                    /* POWERDOWN: the registers stay */
            a->converting = 0;
        } else {
            sim_a16_illegal++;
        }
    }
    for (int i = 0; i < rn; i++)
        r[i] = i < on ? out[i] : 0xFF;                      /* past its answer the line idles high */
    *state = I2CM_DONE;
    return 1;
}

int sim_adc16_general_call(const uint8_t *w, uint8_t wn)
{
    int any = 0;
    if (wn < 1 || w[0] != 0x06)
        return 0;
    for (int d = 0; d < ADC16_N; d++) {
        sim_a16_pins_t p;
        sim_adc16_pins(d, &p);
        if (p.avdd_mv >= 2000.0 && !senv.nak[SIM_S_A16 + d]) {
            a16_reset(&m[d]);
            any = 1;
        }
    }
    return any;
}
#endif /* SENS_ADC16 */
