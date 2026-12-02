/* sensors.c - the telemetry additions on the sensors' bus, without blocking (sensors.h).  The same file on
 * DroneChirp-ECP5 and DroneChirp-TXR; sensors_config.h has each board's map.
 *
 * These schedules share the bus (through sensbus.c, with the TMP117s and monitor.c), one operation at a time:
 *   - on a board with a second ADS7128 for the USB-C's CC lines (sensors_config.h SENS_CC_ADDR: DroneChirp-ECP5's
 *     U1204, since 2026-11-27), every SENS_CC_PERIOD_MS its two lines, first when it is due: the heaters' cap on USB
 *     power depends on them.  The slow ADC's driver, with its auto-sequence mode (SBASA82 8.4.3) so that one
 *     transaction reads both lines: AUTO_SEQ_CH_SEL (12h) = the two channels, DATA_CFG (02h) APPEND_STATUS = 01b (the
 *     4-bit channel ID in each result's low nibble, frame C), SEQUENCE_CFG (10h) SEQ_MODE = 01b, then SEQ_START.  A
 *     reading is then one read of 4 bytes: two consecutive conversions, which in a two-channel sequence are one of
 *     each line in either order; the IDs say which.  Anything else (a reset put it back in manual mode, with no ID)
 *     fails the reading and the configuration is written again.  SYSTEM_STATUS (presence, BOR) and register 20h when
 *     it is first seen, its status once every SENS_PERIOD_MS after.  A failed reading is handed on as "none"
 *     (sensors_cc_take()); a failed chip is tried once a second;
 *   - every SENS_IMU_PERIOD_MS, the LSM6DSO's acceleration (OUTX_L_A 28h, 6 bytes), for the vibration RMS; every
 *     SENS_VIB_WINDOW_MS the whole output block instead (OUT_TEMP_L 20h, 14 bytes: temperature, rate, acceleration),
 *     its control registers checked (CTRL1_XL..CTRL3_C, 10h-12h) and the window's RMS published;
 *   - on a board with 16-bit converters (sensors_config.h SENS_ADC16: the ADS112C04s of adc16.c, which holds their
 *     protocol, table and readings), a scan of their channels every ADC16_PERIOD_MS: a few short operations a
 *     channel, 50 ms apart, so the slow cycle below runs between them;
 *   - every SENS_PERIOD_MS the slow cycle: the BME68x triggered (forced mode), the ADC's channels, the TMP1075s, then
 *     the BME68x read once its measurement is done.
 *
 * The parts, from their data sheets:
 *   TLA2528 / ADS7128 (TI SBAS961A, SBASA82): opcodes 10h single register read, 08h single register write (Table 7).
 *     Manual mode is the reset state (SEQUENCE_CFG 10h = 0, PIN_CFG 05h = 0: all analog, OSR_CFG 03h = 0: no
 *     averaging), so nothing needs configuring and a reset changes nothing.  SYSTEM_STATUS (00h) bit 7 always reads 1:
 *     the presence check; its BOR (bit 0) is cleared by writing 1.  A conversion: write CHANNEL_SEL (11h) = the channel,
 *     then a read frame (here after a repeated START) starts it and returns 12 bits, D11-D4 then D3-D0 0000 (frame A).
 *     The two are told apart by register 20h: the ADS7128's HYSTERESIS_CH0 resets to F0h, the TLA2528 reads 0 past
 *     its map.
 *   TMP1075: Device ID (0Fh) 7500h; Temperature (00h) bits 15-4, 0.0625 C; its power-up configuration (continuous).
 *   BME688 / BME680 (Bosch BST-BME688-DS000): Chip_Id (D0h) 61h; Variant_Id (F0h) 01h for the BME688, 00h the BME680.
 *     The gas heater stays off: heat_off (70h bit 3) = 1 and run_gas (71h bit 5) = 0, written once; nothing else of
 *     the gas side is touched.  Each cycle: ctrl_hum (72h) osrs_h x1, then ctrl_meas (74h) osrs_t x2, osrs_p x4, forced
 *     (4Dh); SENS_ENV_WAIT_MS later meas_status_0 (1Dh) and the data (1Fh-26h), used if new_data (bit 7) is set.  The
 *     calibration (8Ah-A0h, E1h-EAh) is read when the chip is identified, and the integer compensation is the data
 *     sheet's (temperature, pressure and humidity, section 3; test/sim_sensors.c checks it against the floating-point
 *     one).
 *   LSM6DSO (ST DS12140): WHO_AM_I (0Fh) 6Ch; CTRL1_XL (10h) = 6Ch: 416 Hz, +-8 g (0.244 mg/LSB); CTRL2_G (11h) = 68h:
 *     416 Hz, +-1000 dps (35 mdps/LSB); CTRL3_C (12h) = 44h: BDU, IF_INC.  Temperature: 25 C + raw / 256.  Sampling a
 *     416 Hz output at 50 Hz, unsynchronised, still estimates the acceleration's variance over its whole bandwidth
 *     (aliasing moves power, it does not remove it), which is what a vibration RMS needs.
 * A NAK, a bus error or a wrong ID fails the device's cycle; MON_FAIL_COUNT in a row mark it failed (its readings then
 * read 8000h), MON_RECOVER_COUNT good ones clear it, as monitor.c does. */
#include <string.h>
#include "sensors.h"
#include "board.h"
#include "config.h"
#include "sensbus.h"
#ifdef SENS_ADC16
#include "adc16.h"
#endif

#define ADC_OP_READ   0x10
#define ADC_OP_WRITE  0x08
#define ADC_SYSTEM_STATUS 0x00
#define ADC_CHANNEL_SEL 0x11
#define ADC_KIND_REG  0x20
#define TMPX_ID       0x7500u
#define ENV_CHIP_ID   0x61
#define ENV_CTRL_HUM  0x01                    /* osrs_h x1 */
#define ENV_CTRL_MEAS 0x4D                    /* osrs_t x2 (010), osrs_p x4 (011), forced (01) */
#define IMU_WHO       0x6C
static const uint8_t imu_ctrl[3] = { 0x6C, 0x68, 0x44 };

static const uint8_t tmpx_addr[SENS_TMPX_N > 0 ? SENS_TMPX_N : 1] = SENS_TMPX_ADDRS;

typedef struct { uint8_t ided, failed, fails, goods, have, bad; } sdev_t;
#ifdef SENS_CC_ADDR
enum { DV_ADC, DV_ENV, DV_IMU, DV_TMPX0, DV_CC = DV_TMPX0 + SENS_TMPX_N, DV_N };   /* DV_CC: SENS_CC_ADDR's */
#else
enum { DV_ADC, DV_ENV, DV_IMU, DV_TMPX0, DV_N = DV_TMPX0 + SENS_TMPX_N };
#endif
static sdev_t dv[DV_N];

static uint8_t img[SENS_SIZE];
static uint8_t wbuf[4], rbuf[24];
static int busy, busy_who, started;
enum { W_SLOW, W_IMU, W_CC, W_ADC16 };        /* whose operation is on the bus */
static uint32_t t_next, t_imu, t_env_due, t_win, cycles;
/* the slow cycle: job (0 ENV trigger, 1 ADC, 2.. TMP1075s, then ENV read), and its step */
static int job = -1, step;
static uint8_t adc_kind, env_variant;
static uint16_t adc_code[8];
static int16_t tmpx[SENS_TMPX_N > 0 ? SENS_TMPX_N : 1];
static uint8_t env_cal1[23], env_cal2[10], env_raw[10];
static int env_triggered;
/* the IMU's step: 0 ID, 1 control check, 2 control write, 3 sample */
static int istep;
static uint8_t imu_full;                      /* this sample reads the whole block */
static int32_t acc_sum[3];
static int64_t acc_sq[3];
static uint16_t acc_n, win_samples;
typedef struct { uint8_t on, n; } hold_t;
static hold_t al_vtune, al_ref, al_clk;
static uint32_t vdda;
static const uint8_t *calp;
#ifdef SENS_CC_ADDR
/* the CC lines' ADC: a reading's steps (C_CFG0 + k: the configuration's writes); -1 between readings */
enum { C_STATUS, C_BOR, C_KIND, C_CFG0, C_READ = C_CFG0 + 5 };
static const uint8_t cc_cfg[5][2] = {
    { 0x10, 0x00 },                             /* SEQUENCE_CFG: stop the sequencer before changing anything */
    { 0x12, (1u << SENS_CC_CH_CC1) | (1u << SENS_CC_CH_CC2) },   /* AUTO_SEQ_CH_SEL: the two lines */
    { 0x02, 0x10 },                             /* DATA_CFG: APPEND_STATUS 01b, the channel ID */
    { 0x10, 0x01 },                             /* SEQUENCE_CFG: SEQ_MODE 01b, auto-sequence ... */
    { 0x10, 0x11 },                             /* ... and SEQ_START */
};
static int cstep = -1;
static uint8_t cc_bor, cc_ready;              /* cc_ready: 1 a reading to take, 2 a failed one */
static uint8_t cc_cfg_needed = 1;             /* the auto-sequence configuration is to be written (again) */
static uint16_t cc_code[2];
static uint32_t t_cc, t_cc_check;
static uint32_t cc_readings;
#endif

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

uint8_t sensors_read_byte(uint16_t off) { return off < SENS_SIZE ? img[off] : 0xFF; }
#ifdef SENS_CC_ADDR
uint32_t sensors_cc_readings(void) { return cc_readings; }
#endif
uint16_t sensors_get16(uint16_t off) { return (uint16_t)(img[off] | (img[off + 1] << 8)); }
uint32_t sensors_cycles(void) { return cycles; }

static uint16_t s16na(int ok, int32_t x)
{
    if (!ok)
        return 0x8000u;
    return (uint16_t)(int16_t)(x > 32767 ? 32767 : (x < -32767 ? -32767 : x));
}

static int dev_ok(int k) { return dv[k].ided && dv[k].have && !dv[k].failed; }

int sensors_tmpx_c100(int k, int16_t *t)
{
    if (k < 0 || k >= SENS_TMPX_N || !dev_ok(DV_TMPX0 + k))
        return 0;
    *t = tmpx[k];
    return 1;
}

uint16_t sensors_faults(void)
{
    uint16_t f = 0;
    if (dv[DV_ADC].failed) f |= SF_ADC;
    if (dv[DV_ENV].failed) f |= SF_ENV;
    if (dv[DV_IMU].failed) f |= SF_IMU;
#ifdef SENS_CC_ADDR
    if (dv[DV_CC].failed) f |= SF_CC;
#endif
    for (int k = 0; k < SENS_TMPX_N; k++)
        if (dv[DV_TMPX0 + k].failed)
            f |= (uint16_t)SF_TMPX(k);
#ifdef SENS_ADC16
    f |= (uint16_t)((adc16_faults() & 0xFu) << 4);      /* SF_ADC16(k) */
#endif
    return f;
}

uint16_t sensors_alarm(void)
{
    uint16_t a = (uint16_t)((al_vtune.on ? SA_VTUNE : 0) | (al_ref.on ? SA_DET_REF : 0) | (al_clk.on ? SA_DET_CLK : 0));
#ifdef SENS_ADC16
    if (adc16_alarm())
        a |= SA_ADC16;
#endif
    return a;
}

void sensors_init(void)
{
    memset(dv, 0, sizeof dv);
    memset(img, 0, sizeof img);
    for (uint16_t o = SENS_ADC_MV; o < SENS_SIZE; o += 2)
        put16(o, 0x8000u);                  /* nothing read yet */
    put32(SENS_ENV_P, 0x80000000u);
    put16(SENS_VIB_RMS, 0x8000u);
    busy = busy_who = started = 0;
    job = -1;
    cycles = 0;
#ifdef SENS_CC_ADDR
    cc_readings = 0;
    cstep = -1;
    cc_bor = cc_ready = 0;
    cc_cfg_needed = 1;
    cc_code[0] = cc_code[1] = 0;
#endif
    adc_kind = 0;
    env_triggered = 0;
    istep = 0;
    acc_n = win_samples = 0;
    memset(acc_sum, 0, sizeof acc_sum);
    memset(acc_sq, 0, sizeof acc_sq);
    al_vtune = al_ref = al_clk = (hold_t){ 0, 0 };
#ifdef SENS_ADC16
    adc16_init();
#endif
}

static void dev_fail(int k)
{
    dv[k].goods = 0;
    if (dv[k].fails < 255)
        dv[k].fails++;
    if (dv[k].fails >= MON_FAIL_COUNT) {
        dv[k].failed = 1;
        dv[k].ided = 0;                         /* identify it again before trusting it */
    }
}

static void dev_good(int k)
{
    dv[k].fails = 0;
    dv[k].have = 1;
    if (dv[k].failed && ++dv[k].goods >= MON_RECOVER_COUNT)
        dv[k].failed = 0;
}

static void hold(hold_t *h, int cond)
{
    if (cond == h->on) {
        h->n = 0;
    } else if (++h->n >= MON_BAD_CYCLES) {
        h->on = (uint8_t)cond;
        h->n = 0;
    }
}

/* ---- conversions ---------------------------------------------------------------------------------------------- */
static int32_t code_mv(uint16_t code) { return (int32_t)(((uint32_t)code * vdda + 2048u) / 4096u); }
static int32_t adc_mv(int ch) { return code_mv(adc_code[ch]); }

#ifdef SENS_ADC_CH_EXT
void sensors_ext_mv(int ok, int32_t mv)
{
    put16((uint16_t)(SENS_ADC_MV + 2 * SENS_ADC_CH_EXT), s16na(ok, mv));
}
#endif

static int32_t det_cdbm(int k, int32_t mv)
{
    int32_t icpt = DET_INTERCEPT_CDBM, slope = DET_SLOPE_UV_PER_DB;
    if (calp) {
        uint16_t i = (uint16_t)(calp[SENS_CAL_DET_INTERCEPT(k)] | (calp[SENS_CAL_DET_INTERCEPT(k) + 1] << 8));
        uint16_t s = (uint16_t)(calp[SENS_CAL_DET_SLOPE(k)] | (calp[SENS_CAL_DET_SLOPE(k) + 1] << 8));
        if (i != 0xFFFFu)
            icpt = (int16_t)i;
        if (s != 0xFFFFu && s != 0)
            slope = s;
    }
    return mv * 100000 / slope + icpt;          /* P = V / slope + intercept, in 0.01 dBm */
}

/* the ADC's readings; the alarms' hold advances once a cycle (update_alarms), at the cycle's end */
static void publish_adc(int update_alarms)
{
    int ok = dev_ok(DV_ADC);
    for (int ch = 0; ch < 8; ch++) {
#ifdef SENS_ADC_CH_EXT
        if (ch == SENS_ADC_CH_EXT)
            continue;                           /* the board's own reading (sensors_ext_mv()) */
#endif
        put16((uint16_t)(SENS_ADC_MV + 2 * ch), s16na(ok && ((SENS_ADC_CH_MASK >> ch) & 1), adc_mv(ch)));
    }
    int32_t vt = adc_mv(SENS_ADC_CH_VTUNE);
    int32_t dr = det_cdbm(0, adc_mv(SENS_ADC_CH_DET_REF)), dc = det_cdbm(1, adc_mv(SENS_ADC_CH_DET_CLK));
    put16(SENS_VTUNE_MV, s16na(ok, vt));
    put16(SENS_DET_REF_CDBM, s16na(ok, dr));
    put16(SENS_DET_CLK_CDBM, s16na(ok, dc));
    if (!update_alarms)
        return;
    hold(&al_vtune, ok && (vt < SENS_VTUNE_MIN_MV || vt > SENS_VTUNE_MAX_MV));
    hold(&al_ref, ok && (dr < SENS_DET_REF_MIN_CDBM || dr > SENS_DET_REF_MAX_CDBM));
    hold(&al_clk, ok && (dc < SENS_DET_CLK_MIN_CDBM || dc > SENS_DET_CLK_MAX_CDBM));
}

/* the BME68x's compensation, integer, as its data sheet gives it (section 3.3) */
static int16_t le16s(const uint8_t *p) { return (int16_t)(p[0] | (p[1] << 8)); }
static uint16_t le16u(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
#define C1(reg) (env_cal1 + ((reg) - 0x8A))
#define C2(reg) (env_cal2 + ((reg) - 0xE1))

static void env_compensate(int32_t *t_c100, int32_t *rh_c100, uint32_t *p_pa)
{
    uint16_t par_t1 = le16u(C2(0xE9));
    int16_t par_t2 = le16s(C1(0x8A));
    int8_t par_t3 = (int8_t)*C1(0x8C);
    uint16_t par_p1 = le16u(C1(0x8E));
    int16_t par_p2 = le16s(C1(0x90)), par_p4 = le16s(C1(0x94)), par_p5 = le16s(C1(0x96));
    int16_t par_p8 = le16s(C1(0x9C)), par_p9 = le16s(C1(0x9E));
    int8_t par_p3 = (int8_t)*C1(0x92), par_p6 = (int8_t)*C1(0x99), par_p7 = (int8_t)*C1(0x98);
    uint8_t par_p10 = *C1(0xA0);
    uint16_t par_h1 = (uint16_t)((*C2(0xE3) << 4) | (*C2(0xE2) & 0x0F));
    uint16_t par_h2 = (uint16_t)((*C2(0xE1) << 4) | (*C2(0xE2) >> 4));
    int8_t par_h3 = (int8_t)*C2(0xE4), par_h4 = (int8_t)*C2(0xE5), par_h5 = (int8_t)*C2(0xE6), par_h7 = (int8_t)*C2(0xE8);
    uint8_t par_h6 = *C2(0xE7);
    /* env_raw: 1Dh meas_status_0, 1Eh, 1Fh-21h pressure, 22h-24h temperature, 25h-26h humidity */
    int32_t press_adc = (int32_t)(((uint32_t)env_raw[2] << 12) | ((uint32_t)env_raw[3] << 4) | (env_raw[4] >> 4));
    int32_t temp_adc = (int32_t)(((uint32_t)env_raw[5] << 12) | ((uint32_t)env_raw[6] << 4) | (env_raw[7] >> 4));
    int32_t hum_adc = (int32_t)(((uint32_t)env_raw[8] << 8) | env_raw[9]);

    int64_t v1 = ((int64_t)temp_adc >> 3) - ((int64_t)par_t1 << 1);
    int64_t v2 = (v1 * (int64_t)par_t2) >> 11;
    int64_t v3 = ((((v1 >> 1) * (v1 >> 1)) >> 12) * ((int64_t)par_t3 << 4)) >> 14;
    int32_t t_fine = (int32_t)(v2 + v3);
    int32_t temp = ((t_fine * 5) + 128) >> 8;
    *t_c100 = temp;

    int32_t var1 = (t_fine >> 1) - 64000;
    int32_t var2 = ((((var1 >> 2) * (var1 >> 2)) >> 11) * (int32_t)par_p6) >> 2;
    var2 = var2 + ((var1 * (int32_t)par_p5) << 1);
    var2 = (var2 >> 2) + ((int32_t)par_p4 << 16);
    var1 = (((((var1 >> 2) * (var1 >> 2)) >> 13) * ((int32_t)par_p3 << 5)) >> 3) + (((int32_t)par_p2 * var1) >> 1);
    var1 = var1 >> 18;
    var1 = ((32768 + var1) * (int32_t)par_p1) >> 15;
    int32_t pc = 1048576 - press_adc;
    pc = (int32_t)((uint32_t)(pc - (var2 >> 12)) * (uint32_t)3125);
    if (var1 == 0) {
        *p_pa = 0;
    } else {
        if ((uint32_t)pc >= (1u << 30))
            pc = (int32_t)(((uint32_t)pc / (uint32_t)var1) << 1);
        else
            pc = (int32_t)(((uint32_t)pc << 1) / (uint32_t)var1);
        int32_t w1 = ((int32_t)par_p9 * (int32_t)(((pc >> 3) * (pc >> 3)) >> 13)) >> 12;
        int32_t w2 = ((int32_t)(pc >> 2) * (int32_t)par_p8) >> 13;
        int32_t w3 = ((int32_t)(pc >> 8) * (int32_t)(pc >> 8) * (int32_t)(pc >> 8) * (int32_t)par_p10) >> 17;
        pc = pc + ((w1 + w2 + w3 + ((int32_t)par_p7 << 7)) >> 4);
        *p_pa = (uint32_t)pc;
    }

    int32_t ts = temp;
    int32_t h1 = hum_adc - (int32_t)((int32_t)par_h1 << 4) - (((ts * (int32_t)par_h3) / 100) >> 1);
    int32_t h2 = ((int32_t)par_h2 * (((ts * (int32_t)par_h4) / 100) +
                  (((ts * ((ts * (int32_t)par_h5) / 100)) >> 6) / 100) + (int32_t)(1 << 14))) >> 10;
    int32_t h3 = h1 * h2;
    int32_t h4 = (((int32_t)par_h6 << 7) + ((ts * (int32_t)par_h7) / 100)) >> 4;
    int32_t h5 = ((h3 >> 14) * (h3 >> 14)) >> 10;
    int32_t h6 = (h4 * h5) >> 1;
    int32_t hum = (((h3 + h6) >> 10) * 1000) >> 12;   /* milli-%RH */
    if (hum > 100000) hum = 100000;
    if (hum < 0) hum = 0;
    *rh_c100 = (hum + 5) / 10;
}

static void publish_env(void)
{
    int ok = dev_ok(DV_ENV);
    int32_t t = 0, rh = 0;
    uint32_t p = 0;
    if (ok)
        env_compensate(&t, &rh, &p);
    put16(SENS_ENV_T, s16na(ok, t));
    put16(SENS_ENV_RH, ok ? (uint16_t)rh : 0x8000u);
    put32(SENS_ENV_P, ok ? p : 0x80000000u);
}

static void publish_tmpx(void)
{
    for (int k = 0; k < SENS_TMPX_N; k++)
        put16((uint16_t)(SENS_TEMPX2 + 2 * k), s16na(dev_ok(DV_TMPX0 + k), tmpx[k]));
}

static uint32_t isqrt64(uint64_t x)
{
    uint64_t r = 0, bit = (uint64_t)1 << 62;
    while (bit > x)
        bit >>= 2;
    while (bit) {
        if (x >= r + bit) {
            x -= r + bit;
            r = (r >> 1) + bit;
        } else {
            r >>= 1;
        }
        bit >>= 2;
    }
    return (uint32_t)r;
}

/* the vibration window's RMS about the mean, per axis and together, in mg (0.244 mg a step) */
static void vib_publish(void)
{
    uint64_t tot = 0;
    int ok = dev_ok(DV_IMU) && acc_n >= 2;
    for (int a = 0; a < 3; a++) {
        uint64_t v = 0;
        if (ok) {
            int64_t num = (int64_t)acc_n * acc_sq[a] - (int64_t)acc_sum[a] * acc_sum[a];   /* n^2 var, LSB^2 */
            if (num < 0)
                num = 0;
            v = (uint64_t)num * 59536u / ((uint64_t)acc_n * acc_n);     /* var in (0.01 mg)^2: 24.4^2 = 595.36 */
            v /= 100u;
        }
        tot += v;
        put16((uint16_t)(SENS_VIB_AXIS + 2 * a), ok ? (uint16_t)((isqrt64(v) + 50) / 100) : 0x8000u);
    }
    put16(SENS_VIB_RMS, ok ? (uint16_t)((isqrt64(tot) + 50) / 100) : 0x8000u);
    put16(SENS_IMU_SAMPLES, acc_n);
    win_samples = acc_n;
    acc_n = 0;
    memset(acc_sum, 0, sizeof acc_sum);
    memset(acc_sq, 0, sizeof acc_sq);
}

static void imu_publish_full(void)
{
    int ok = dev_ok(DV_IMU);
    int16_t t = le16s(rbuf), g[3], a[3];
    for (int i = 0; i < 3; i++) {
        g[i] = le16s(rbuf + 2 + 2 * i);
        a[i] = le16s(rbuf + 8 + 2 * i);
    }
    for (int i = 0; i < 3; i++) {
        put16((uint16_t)(SENS_ACC_MG + 2 * i), s16na(ok, ((int32_t)a[i] * 244 + (a[i] >= 0 ? 500 : -500)) / 1000));
        put16((uint16_t)(SENS_GYRO_DDPS + 2 * i), s16na(ok, ((int32_t)g[i] * 35 + (g[i] >= 0 ? 50 : -50)) / 100));
    }
    put16(SENS_IMU_T, s16na(ok, 2500 + ((int32_t)t * 100 + (t >= 0 ? 128 : -128)) / 256));
}

static void acc_add(const uint8_t *p)
{
    for (int i = 0; i < 3; i++) {
        int32_t x = le16s(p + 2 * i);
        acc_sum[i] += x;
        acc_sq[i] += (int64_t)x * x;
    }
    acc_n++;
}

/* ---- the IMU's schedule ---------------------------------------------------------------------------------------- */
static int imu_op(uint8_t *wn, uint8_t *rn)
{
    *wn = 1;
    switch (istep) {
    case 0: wbuf[0] = 0x0F; *rn = 1; return 0;                         /* WHO_AM_I */
    case 1: wbuf[0] = 0x10; *rn = 3; return 0;                         /* CTRL1_XL..CTRL3_C */
    case 2: wbuf[0] = 0x10; memcpy(wbuf + 1, imu_ctrl, 3); *wn = 4; *rn = 0; return 0;
    default:
        wbuf[0] = imu_full ? 0x20 : 0x28;
        *rn = imu_full ? 14 : 6;
        return 0;
    }
}

static void imu_after(int r, uint32_t now)
{
    if (r != I2CM_DONE) {
        dev_fail(DV_IMU);
        istep = dv[DV_IMU].ided ? 3 : 0;
        return;
    }
    switch (istep) {
    case 0:
        if (rbuf[0] != IMU_WHO) {
            dev_fail(DV_IMU);
            return;
        }
        dv[DV_IMU].ided = 1;
        istep = 1;
        return;
    case 1:
        istep = memcmp(rbuf, imu_ctrl, 3) ? 2 : 3;                    /* lost (a reset), or never set: write it */
        return;
    case 2:
        istep = 1;                                                      /* and read it back */
        return;
    default:
        dev_good(DV_IMU);
        acc_add(imu_full ? rbuf + 8 : rbuf);
        if (imu_full) {
            imu_publish_full();
            istep = 1;                                                  /* the control check, once a window */
        }
        if ((int32_t)(now - t_win) >= SENS_VIB_WINDOW_MS) {
            t_win += SENS_VIB_WINDOW_MS;
            if ((int32_t)(now - t_win) >= SENS_VIB_WINDOW_MS)
                t_win = now;                                            /* far behind: start again from now */
            vib_publish();
        }
        return;
    }
}

/* ---- the CC lines' ADC (SENS_CC_ADDR) ------------------------------------------------------------------------- */
#ifdef SENS_CC_ADDR
int sensors_cc_take(uint32_t mv[2])
{
    int r = cc_ready;
    cc_ready = 0;
    mv[0] = r == 1 ? (uint32_t)code_mv(cc_code[0]) : 0u;
    mv[1] = r == 1 ? (uint32_t)code_mv(cc_code[1]) : 0u;
    return r;
}

/* a reading ended, done (ok) or not: hand it over, and the next one SENS_CC_PERIOD_MS after this one was due (a failed
 * chip: SENS_PERIOD_MS); behind, no catching up in a burst */
static void cc_end(uint32_t now, int ok)
{
    if (ok)
        dev_good(DV_CC);
    else
        dev_fail(DV_CC);
    cc_ready = (uint8_t)(ok && dev_ok(DV_CC) ? 1 : 2);
    cc_readings++;
    cstep = -1;
    uint32_t per = dv[DV_CC].failed ? SENS_PERIOD_MS : SENS_CC_PERIOD_MS;
    t_cc += per;
    if ((int32_t)(now - t_cc) >= 0)
        t_cc = now + per;
}

/* the operation for cstep, or -1 if the step is skipped */
static int cc_op(uint32_t now, uint8_t *wn, uint8_t *rn)
{
    switch (cstep) {
    case C_STATUS:                              /* presence and BOR: identifying it, then once a slow period */
        cc_bor = 0;
        if (dv[DV_CC].ided && (int32_t)(now - t_cc_check) < SENS_PERIOD_MS)
            return -1;
        wbuf[0] = ADC_OP_READ; wbuf[1] = ADC_SYSTEM_STATUS; *wn = 2; *rn = 1;
        return 0;
    case C_BOR:                                 /* a reset since: clear BOR, and configure it again */
        if (!cc_bor)
            return -1;
        wbuf[0] = ADC_OP_WRITE; wbuf[1] = ADC_SYSTEM_STATUS; wbuf[2] = 0x01; *wn = 3; *rn = 0;
        return 0;
    case C_KIND:
        if (dv[DV_CC].ided)
            return -1;
        wbuf[0] = ADC_OP_READ; wbuf[1] = ADC_KIND_REG; *wn = 2; *rn = 1;
        return 0;
    case C_READ:                                /* two conversions, a frame C each */
        *wn = 0; *rn = 4;
        return 0;
    default:                                    /* C_CFG0 + k */
        if (!cc_cfg_needed)
            return -1;
        wbuf[0] = ADC_OP_WRITE; wbuf[1] = cc_cfg[cstep - C_CFG0][0]; wbuf[2] = cc_cfg[cstep - C_CFG0][1];
        *wn = 3; *rn = 0;
        return 0;
    }
}

static void cc_after(int r, uint32_t now)
{
    if (r != I2CM_DONE) {
        cc_end(now, 0);
        return;
    }
    if (cstep == C_STATUS) {
        if (!(rbuf[0] & 0x80)) {                /* SYSTEM_STATUS bit 7 always reads 1: something else */
            cc_end(now, 0);
            return;
        }
        cc_bor = rbuf[0] & 1;
        if (cc_bor)
            cc_cfg_needed = 1;                  /* reset since: back in manual mode */
        t_cc_check = now;
    } else if (cstep == C_KIND) {
        dv[DV_CC].ided = 1;                     /* either part of the family: the protocol is the same */
        cc_cfg_needed = 1;
    } else if (cstep == C_CFG0 + 4) {
        cc_cfg_needed = 0;
    } else if (cstep == C_READ) {
        uint8_t got = 0;
        for (int f = 0; f < 2; f++) {
            uint8_t id = rbuf[2 * f + 1] & 0x0F;
            int line = id == SENS_CC_CH_CC1 ? 0 : id == SENS_CC_CH_CC2 ? 1 : -1;
            if (line < 0 || (got & (1u << line)))
                break;
            got |= (uint8_t)(1u << line);
            cc_code[line] = (uint16_t)((rbuf[2 * f] << 4) | (rbuf[2 * f + 1] >> 4));
        }
        if (got != 3) {                         /* not one of each: not (or no longer) in auto-sequence */
            cc_cfg_needed = 1;
            cc_end(now, 0);
            return;
        }
    }
    if (++cstep > C_READ)
        cc_end(now, 1);
}

/* 1: the caller stops here this pass (an operation started, or the bus is taken); 0: nothing of the CC's to do */
static int cc_poll(uint32_t now)
{
    if (cstep < 0) {
        if ((int32_t)(now - t_cc) < 0)
            return 0;
        cstep = C_STATUS;
    }
    for (;;) {
        uint8_t wn, rn;
        if (cc_op(now, &wn, &rn) < 0) {
            cstep++;
            continue;
        }
        int r = sb_start(SB_SENSORS, SENS_CC_ADDR, wbuf, wn, rn ? rbuf : 0, rn, now);
        if (r == SB_TAKEN)
            return 1;
        if (r == SB_REFUSED) {
            cc_after(I2CM_ERR, now);
            return 1;
        }
        busy = 1;
        busy_who = W_CC;
        return 1;
    }
}
#endif

/* ---- the slow cycle -------------------------------------------------------------------------------------------- */
#define JOB_ENV_TRIG 0
#define JOB_ADC 1
#define JOB_TMPX0 2
#define JOB_ENV_READ (JOB_TMPX0 + SENS_TMPX_N)
#define JOB_END (JOB_ENV_READ + 1)
enum { E_ID, E_VAR, E_CAL1, E_CAL2, E_GAS, E_TRIG };        /* the ENV trigger job's steps */
enum { A_STATUS, A_BOR, A_KIND, A_CH0 };                     /* the ADC's: A_CH0 + channel */

static int dev_of_job(int j)
{
    if (j == JOB_ENV_TRIG || j == JOB_ENV_READ) return DV_ENV;
    if (j == JOB_ADC) return DV_ADC;
    return DV_TMPX0 + (j - JOB_TMPX0);
}

static uint8_t job_addr(int j)
{
    if (j == JOB_ENV_TRIG || j == JOB_ENV_READ) return SENS_ENV_ADDR;
    if (j == JOB_ADC) return SENS_ADC_ADDR;
    return tmpx_addr[j - JOB_TMPX0];
}

/* the operation for (job, step), or -1 if the step is skipped; -2: wait (the BME68x is not done yet) */
static int slow_op(uint32_t now, uint8_t *wn, uint8_t *rn)
{
    int d = dev_of_job(job);
    *wn = 1;
    *rn = 2;
    if (job == JOB_ENV_TRIG) {
        switch (step) {
        case E_ID: if (dv[d].ided) return -1; wbuf[0] = 0xD0; *rn = 1; return 0;
        case E_VAR: if (dv[d].ided) return -1; wbuf[0] = 0xF0; *rn = 1; return 0;
        case E_CAL1: if (dv[d].ided) return -1; wbuf[0] = 0x8A; *rn = 23; return 0;
        case E_CAL2: if (dv[d].ided) return -1; wbuf[0] = 0xE1; *rn = 10; return 0;
        case E_GAS:
            if (dv[d].ided) return -1;
            wbuf[0] = 0x70; wbuf[1] = 0x08; wbuf[2] = 0x71; wbuf[3] = 0x00;     /* heat_off; run_gas 0, nb_conv 0 */
            *wn = 4; *rn = 0; return 0;
        case E_TRIG:
            wbuf[0] = 0x72; wbuf[1] = ENV_CTRL_HUM; wbuf[2] = 0x74; wbuf[3] = ENV_CTRL_MEAS;
            *wn = 4; *rn = 0; return 0;
        default: return -1;
        }
    }
    if (job == JOB_ENV_READ) {
        if (step > 0 || !env_triggered) return -1;
        if ((int32_t)(now - t_env_due) < 0) return -2;
        wbuf[0] = 0x1D; *rn = 10; return 0;
    }
    if (job == JOB_ADC) {
        switch (step) {
        case A_STATUS: wbuf[0] = ADC_OP_READ; wbuf[1] = ADC_SYSTEM_STATUS; *wn = 2; *rn = 1; return 0;
        case A_BOR:                             /* reached only when A_STATUS saw BOR set */
            wbuf[0] = ADC_OP_WRITE; wbuf[1] = ADC_SYSTEM_STATUS; wbuf[2] = 0x01; *wn = 3; *rn = 0; return 0;
        case A_KIND:
            if (dv[d].ided) return -1;
            wbuf[0] = ADC_OP_READ; wbuf[1] = ADC_KIND_REG; *wn = 2; *rn = 1; return 0;
        default: {
            int ch = step - A_CH0;
            if (ch >= 8) return -1;
            if (!((SENS_ADC_CH_MASK >> ch) & 1)) return -1;
            wbuf[0] = ADC_OP_WRITE; wbuf[1] = ADC_CHANNEL_SEL; wbuf[2] = (uint8_t)ch; *wn = 3; *rn = 2; return 0;
        }
        }
    }
    /* a TMP1075 */
    if (step == 0) { if (dv[d].ided) return -1; wbuf[0] = 0x0F; return 0; }
    if (step == 1) { wbuf[0] = 0x00; return 0; }
    return -1;
}

static int job_steps(int j)
{
    if (j == JOB_ENV_TRIG) return E_TRIG + 1;
    if (j == JOB_ENV_READ) return 1;
    if (j == JOB_ADC) return A_CH0 + 8;
    return 2;
}

static void cycle_end(void);

/* the next job; after the last, the cycle ends (however the last one ended) */
static void next_job(void)
{
    job++;
    step = 0;
    if (job >= JOB_END) {
        job = -1;
        cycle_end();
    }
}

static void job_fail(void)
{
    int d = dev_of_job(job);
    if (!dv[d].bad) {
        dv[d].bad = 1;
        dev_fail(d);
    }
    if (job == JOB_ENV_TRIG)
        env_triggered = 0;
    next_job();
}

static void slow_after(int r, uint32_t now)
{
    int d = dev_of_job(job);
    if (r != I2CM_DONE) {
        job_fail();
        return;
    }
    if (job == JOB_ENV_TRIG) {
        if (step == E_ID && rbuf[0] != ENV_CHIP_ID) { job_fail(); return; }
        if (step == E_VAR) env_variant = rbuf[0];
        if (step == E_CAL1) memcpy(env_cal1, rbuf, sizeof env_cal1);
        if (step == E_CAL2) memcpy(env_cal2, rbuf, sizeof env_cal2);
        if (step == E_GAS) dv[d].ided = 1;
        if (step == E_TRIG) {
            env_triggered = 1;
            t_env_due = now + SENS_ENV_WAIT_MS;
        }
    } else if (job == JOB_ENV_READ) {
        if (!(rbuf[0] & 0x80)) { job_fail(); return; }                 /* new_data not set: no measurement */
        memcpy(env_raw, rbuf, sizeof env_raw);
        env_triggered = 0;
    } else if (job == JOB_ADC) {
        if (step == A_STATUS && !(rbuf[0] & 0x80)) { job_fail(); return; }   /* bit 7 always reads 1 */
        if (step == A_KIND) {
            adc_kind = rbuf[0] == 0xF0 ? SENS_ADC_ADS7128 : SENS_ADC_TLA2528;
            dv[d].ided = 1;
        }
        if (step >= A_CH0)
            adc_code[step - A_CH0] = (uint16_t)((rbuf[0] << 4) | (rbuf[1] >> 4));
        if (step == A_STATUS && !(rbuf[0] & 1))
            step++;                                                     /* no BOR to clear */
    } else {
        uint16_t v = (uint16_t)((rbuf[0] << 8) | rbuf[1]);
        if (step == 0) {
            if (v != TMPX_ID) { job_fail(); return; }
            dv[d].ided = 1;
        } else {
            int32_t c = (int32_t)(int16_t)v * 100;
            c = c >= 0 ? (c + 128) / 256 : -((-c + 128) / 256);
            if (c < TEMP_PLAUSIBLE_MIN_C100 || c > TEMP_PLAUSIBLE_MAX_C100) { job_fail(); return; }
            tmpx[job - JOB_TMPX0] = (int16_t)c;
        }
    }
    step++;
}

/* a job ended with every step done: its device is good this cycle (the BME68x at its read) */
static void job_done(void)
{
    int d = dev_of_job(job);
    if (job != JOB_ENV_TRIG && !dv[d].bad)
        dev_good(d);
    if (job == JOB_ADC) publish_adc(0);
    if (job >= JOB_TMPX0 && job < JOB_ENV_READ) publish_tmpx();
    if (job == JOB_ENV_READ) publish_env();
    next_job();
}

static void cycle_start(void)
{
    for (int k = 0; k < DV_N; k++) {
#ifdef SENS_CC_ADDR
        if (k == DV_CC)
            continue;                                                   /* its own readings' (cc_end) */
#endif
        if (k != DV_IMU)
            dv[k].bad = 0;
    }
    job = 0;
    step = 0;
}

static void cycle_end(void)
{
    cycles++;
    publish_adc(1);                                                     /* a failed chip's readings go to 8000h */
    publish_tmpx();
    publish_env();
    put16(SENS_ALARM, sensors_alarm());
    put16(SENS_FAULTS, sensors_faults());
    put16(SENS_INFO, (uint16_t)(adc_kind | (env_variant == 0x01 ? 4u : 0u) | ((unsigned)SENS_TMPX_N << 8)));
    put16(SENS_CYCLES, (uint16_t)cycles);
}

void sensors_poll(uint32_t now, uint32_t vdda_mv, const uint8_t *cal)
{
    vdda = vdda_mv ? vdda_mv : 3300u;
    calp = cal;
    if (busy) {
        int who = busy_who;
        int r = sb_poll(SB_SENSORS, now);
        if (r == I2CM_BUSY)
            return;
        busy = 0;
        if (who == W_IMU)
            imu_after(r, now);
#ifdef SENS_CC_ADDR
        else if (who == W_CC)
            cc_after(r, now);
#endif
#ifdef SENS_ADC16
        else if (who == W_ADC16)
            adc16_done(r == I2CM_DONE, now, calp);
#endif
        else
            slow_after(r, now);
        return;                                 /* the next operation on a later call: the bus is free meanwhile */
    }
    if (!started) {
        started = 1;
        t_next = now + SENS_FIRST_MS;
        t_imu = now + SENS_FIRST_MS;
        t_win = t_imu;
#ifdef SENS_CC_ADDR
        t_cc = now;                             /* at once: the TMP117s' general-call resets are over */
        t_cc_check = now;
#endif
    }
#ifdef SENS_CC_ADDR
    if (cc_poll(now))                           /* the CC lines first, when due */
        return;
#endif
    /* the IMU first, when it is due */
    if ((int32_t)(now - t_imu) >= 0) {
        uint8_t wn, rn;
        if (istep >= 3) {
            imu_full = (uint8_t)((int32_t)(now - t_win) >= SENS_VIB_WINDOW_MS - SENS_IMU_PERIOD_MS);
        }
        imu_op(&wn, &rn);
        int r = sb_start(SB_SENSORS, SENS_IMU_ADDR, wbuf, wn, rn ? rbuf : 0, rn, now);
        if (r == SB_TAKEN)
            return;
        if (istep >= 3 || istep == 0 || r == SB_REFUSED) {   /* a sample or an identification uses up a period */
            uint32_t per = dv[DV_IMU].failed ? SENS_VIB_WINDOW_MS : SENS_IMU_PERIOD_MS;   /* a missing one: 1 Hz */
            t_imu += per;
            if ((int32_t)(now - t_imu) >= 0)
                t_imu = now + per;              /* behind: no catching up in a burst */
        }
        if (r == SB_REFUSED) {
            imu_after(I2CM_ERR, now);
            return;
        }
        busy = 1;
        busy_who = W_IMU;
        return;
    }
#ifdef SENS_ADC16
    /* the 16-bit converters, when one has an operation due (adc16.c) */
    {
        uint8_t addr, wn, rn, *r;
        const uint8_t *w;
        if (adc16_next(now, &addr, &w, &wn, &r, &rn)) {
            int s = sb_start(SB_SENSORS, addr, w, wn, rn ? r : 0, rn, now);
            if (s == SB_TAKEN)
                return;
            if (s == SB_REFUSED) {
                adc16_done(0, now, calp);
                return;
            }
            busy = 1;
            busy_who = W_ADC16;
            return;
        }
    }
#endif
    if (job < 0) {
        if ((int32_t)(now - t_next) < 0)
            return;
        t_next = now + SENS_PERIOD_MS;
        cycle_start();
    }
    for (;;) {
        uint8_t wn, rn;
        if (step >= job_steps(job)) {
            job_done();
            if (job < 0)
                return;                         /* the cycle has ended (next_job) */
            continue;
        }
        int o = slow_op(now, &wn, &rn);
        if (o == -2)
            return;                             /* the BME68x is still measuring */
        if (o < 0) {
            step++;
            continue;
        }
        int r = sb_start(SB_SENSORS, job_addr(job), wbuf, wn, rn ? rbuf : 0, rn, now);
        if (r == SB_TAKEN)
            return;
        if (r == SB_REFUSED) {
            slow_after(I2CM_ERR, now);
            return;
        }
        busy = 1;
        busy_who = W_SLOW;
        return;
    }
}
