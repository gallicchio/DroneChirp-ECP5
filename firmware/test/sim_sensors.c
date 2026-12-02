/* sim_sensors.c - the models of sim_sensors.h. */
#include <math.h>
#include <string.h>
#include "sim.h"
#include "sim_sensors.h"
#include "sensors.h"
#ifdef SENS_ADC16
#include "sim_adc16.h"
#include "adc16.h"
#endif

sens_env_t senv;
uint32_t sim_env_heat_writes, sim_env_measurements, sim_imu_reads, sim_adc_conversions, sim_cc_conversions;
int sim_env_heat_off;

static const uint8_t tmpx_addr[SENS_TMPX_N > 0 ? SENS_TMPX_N : 1] = SENS_TMPX_ADDRS;

/* ---- the ADCs: the slow one (SENS_ADC_ADDR) and, on a board with it, the CC lines' (SENS_CC_ADDR: DroneChirp-ECP5's
 * U1204, an ADS7128, AIN0 env.cc_mv[0], AIN1 env.cc_mv[1], the rest unconnected: 0 V) ------------------------------- */
/* Each with DATA_CFG (02h: APPEND_STATUS 01b puts the channel ID in a result's low nibble), SEQUENCE_CFG (10h: SEQ_MODE
 * 01b and SEQ_START run the sequencer, which converts the channels of AUTO_SEQ_CH_SEL (12h) in ascending order, one a
 * conversion, from the lowest when it starts) and CHANNEL_SEL (11h, manual mode); every register 00h at reset but
 * SYSTEM_STATUS (BOR set).  A read frame of n bytes is n / 2 conversions in a row. */
typedef struct { uint8_t status, chsel, data_cfg, seq_cfg, seq_ch, seq_pos; } adc_model_t;
static adc_model_t adcm[2];
uint32_t sim_cc_config_writes;

static void adc_reset(adc_model_t *m) { memset(m, 0, sizeof *m); m->status = 0x81; }
void sim_adc_power_cycle(void) { adc_reset(&adcm[0]); }
void sim_cc_adc_power_cycle(void) { adc_reset(&adcm[1]); }

/* the channel the next conversion takes, and the sequencer's step */
static uint8_t adc_next_channel(adc_model_t *m)
{
    if ((m->seq_cfg & 0x13) != 0x11 || !m->seq_ch)
        return m->chsel;                                 /* manual mode (or a sequence with no channel) */
    for (int i = 0; i < 8; i++) {
        uint8_t c = (uint8_t)((m->seq_pos + i) & 7);
        if ((m->seq_ch >> c) & 1) {
            m->seq_pos = (uint8_t)((c + 1) & 7);
            return c;
        }
    }
    return 0;
}

static int adc_access(int which, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn)
{
    adc_model_t *m = &adcm[which];
    uint8_t *adc_status = &m->status, *adc_chsel = &m->chsel;
    int reg_read = 0;
    uint8_t reg = 0;
    if (wn >= 2 && w[0] == 0x10) {                       /* single register read: the next read frame returns it */
        reg_read = 1;
        reg = w[1];
    } else if (wn >= 3 && w[0] == 0x08) {                /* single register write */
        if (w[1] == 0x00)
            *adc_status &= (uint8_t)~(w[2] & 0x09);      /* BOR and OSR_DONE are write-1-to-clear */
        else if (w[1] == 0x11)
            *adc_chsel = w[2] & 0x0F;
        else if (w[1] == 0x02)
            m->data_cfg = w[2] & 0xB0;
        else if (w[1] == 0x12)
            m->seq_ch = w[2];
        else if (w[1] == 0x10) {
            if ((w[2] & 0x10) && !(m->seq_cfg & 0x10))
                m->seq_pos = 0;                          /* SEQ_START: from the lowest channel */
            m->seq_cfg = w[2] & 0x13;
        }
        if (which && (w[1] == 0x02 || w[1] == 0x10 || w[1] == 0x12))
            sim_cc_config_writes++;
    }
    if (rn == 0)
        return I2CM_DONE;
    if (reg_read) {
        int ads = which ? 1 : senv.adc_ads7128;          /* U1204 is an ADS7128 */
        r[0] = reg == 0x00 ? (uint8_t)(*adc_status | 0x80) : reg == 0x20 ? (ads ? 0xF0 : 0x00) : 0x00;
        for (int i = 1; i < rn; i++)
            r[i] = 0;
        return I2CM_DONE;
    }
    /* a read frame: a conversion each two bytes, of the selected channel or the sequencer's */
    for (int i = 0; i + 1 < rn; i += 2) {
        uint8_t ch = adc_next_channel(m);
        double mv = ch >= 8 ? 0.0 : which ? (ch < 2 ? env.cc_mv[ch] : 0.0) : senv.adc_mv[ch];
        long code = lround(mv / env.vdda_mv * 4096.0);
        if (code < 0) code = 0;
        if (code > 4095) code = 4095;
        if (which)
            sim_cc_conversions++;
        else
            sim_adc_conversions++;
        r[i] = (uint8_t)(code >> 4);
        r[i + 1] = (uint8_t)(((code & 0xF) << 4) | ((m->data_cfg & 0x30) == 0x10 ? (ch & 0xF) : 0));
    }
    return I2CM_DONE;
}

/* ---- the extra TMP1075s ------------------------------------------------------------------------------------------- */
static uint8_t tmpx_ptr[8];
static uint64_t tmpx_reset_us[8];

static int tmpx_access(int k, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn)
{
    if (wn >= 1)
        tmpx_ptr[k] = w[0];
    if (rn == 2) {
        uint16_t v = 0;
        if (tmpx_ptr[k] == 0x0F)
            v = senv.wrong_id[SIM_S_TMPX0 + k] ? 0x1234 : 0x7500;
        else if (tmpx_ptr[k] == 0x00 && sim_us - tmpx_reset_us[k] >= 27800)
            v = (uint16_t)((uint16_t)(int16_t)lround(senv.tmpx_c[k] / 0.0625) << 4);
        r[0] = (uint8_t)(v >> 8);
        r[1] = (uint8_t)v;
    }
    return I2CM_DONE;
}

/* ---- the BME68x --------------------------------------------------------------------------------------------------- */
static uint8_t env_reg[256], env_ptr;
static uint64_t env_done_us;
static int env_measuring;
/* the model's calibration: values in the range a real BME680/688 reports */
static const uint16_t par_t1 = 26205;
static const int16_t par_t2 = 26214;
static const int8_t par_t3 = 3;
static const uint16_t par_p1 = 36015;
static const int16_t par_p2 = -10483, par_p4 = 6956, par_p5 = -108, par_p8 = -3567, par_p9 = -2546;
static const int8_t par_p3 = 88, par_p6 = 30, par_p7 = 61;
static const uint8_t par_p10 = 30;
static const uint16_t par_h1 = 772, par_h2 = 1020;
static const int8_t par_h3 = 0, par_h4 = 45, par_h5 = 20, par_h7 = -100;
static const uint8_t par_h6 = 120;

static void put_le16(uint8_t reg, uint16_t v) { env_reg[reg] = (uint8_t)v; env_reg[reg + 1] = (uint8_t)(v >> 8); }

static void env_cal_load(void)
{
    put_le16(0xE9, par_t1); put_le16(0x8A, (uint16_t)par_t2); env_reg[0x8C] = (uint8_t)par_t3;
    put_le16(0x8E, par_p1); put_le16(0x90, (uint16_t)par_p2); env_reg[0x92] = (uint8_t)par_p3;
    put_le16(0x94, (uint16_t)par_p4); put_le16(0x96, (uint16_t)par_p5); env_reg[0x98] = (uint8_t)par_p7;
    env_reg[0x99] = (uint8_t)par_p6; put_le16(0x9C, (uint16_t)par_p8); put_le16(0x9E, (uint16_t)par_p9);
    env_reg[0xA0] = par_p10;
    env_reg[0xE3] = (uint8_t)(par_h1 >> 4);
    env_reg[0xE2] = (uint8_t)((par_h1 & 0x0F) | ((par_h2 & 0x0F) << 4));
    env_reg[0xE1] = (uint8_t)(par_h2 >> 4);
    env_reg[0xE4] = (uint8_t)par_h3; env_reg[0xE5] = (uint8_t)par_h4; env_reg[0xE6] = (uint8_t)par_h5;
    env_reg[0xE7] = par_h6; env_reg[0xE8] = (uint8_t)par_h7;
}

/* the data sheet's floating-point compensation (BST-BME688-DS000 section 3.3; Bosch's API in double) */
double sim_env_temp_f(uint32_t temp_adc, double *t_fine)
{
    double v1 = ((double)temp_adc / 16384.0 - (double)par_t1 / 1024.0) * (double)par_t2;
    double v2 = ((double)temp_adc / 131072.0 - (double)par_t1 / 8192.0) *
                ((double)temp_adc / 131072.0 - (double)par_t1 / 8192.0) * ((double)par_t3 * 16.0);
    *t_fine = v1 + v2;
    return *t_fine / 5120.0;
}

static double env_press_f(uint32_t press_adc, double t_fine)
{
    double var1 = t_fine / 2.0 - 64000.0;
    double var2 = var1 * var1 * ((double)par_p6 / 131072.0);
    var2 = var2 + var1 * (double)par_p5 * 2.0;
    var2 = var2 / 4.0 + (double)par_p4 * 65536.0;
    var1 = (((double)par_p3 * var1 * var1) / 16384.0 + (double)par_p2 * var1) / 524288.0;
    var1 = (1.0 + var1 / 32768.0) * (double)par_p1;
    double p = 1048576.0 - (double)press_adc;
    p = ((p - var2 / 4096.0) * 6250.0) / var1;
    var1 = (double)par_p9 * p * p / 2147483648.0;
    var2 = p * ((double)par_p8 / 32768.0);
    double var3 = (p / 256.0) * (p / 256.0) * (p / 256.0) * ((double)par_p10 / 131072.0);
    return p + (var1 + var2 + var3 + (double)par_p7 * 128.0) / 16.0;
}

static double env_hum_f(uint32_t hum_adc, double temp_comp)
{
    double var1 = (double)hum_adc - ((double)par_h1 * 16.0 + ((double)par_h3 / 2.0) * temp_comp);
    double var2 = var1 * (((double)par_h2 / 262144.0) * (1.0 + ((double)par_h4 / 16384.0) * temp_comp +
                                                          ((double)par_h5 / 1048576.0) * temp_comp * temp_comp));
    double var3 = (double)par_h6 / 16384.0, var4 = (double)par_h7 / 2097152.0;
    return var2 + (var3 + var4 * temp_comp) * var2 * var2;
}

/* the raw value whose compensation is `want`: bisection over [0, top) on a monotonic function */
static uint32_t invert(double want, uint32_t top, int increasing, double (*f)(uint32_t, double), double arg)
{
    uint32_t lo = 0, hi = top - 1;
    while (lo < hi) {
        uint32_t mid = lo + (hi - lo) / 2;
        double y = f(mid, arg);
        if ((y < want) == (increasing != 0))
            lo = mid + 1;
        else
            hi = mid;
    }
    return lo;
}

static double temp_of(uint32_t a, double unused) { double tf; (void)unused; return sim_env_temp_f(a, &tf); }

static void env_measure_done(void)
{
    double tf;
    uint32_t ta = invert(senv.env_t_c, 1u << 20, 1, temp_of, 0);
    double tc = sim_env_temp_f(ta, &tf);
    uint32_t pa = invert(senv.env_p_pa, 1u << 20, 0, env_press_f, tf);
    uint32_t ha = invert(senv.env_rh, 1u << 16, 1, env_hum_f, tc);
    env_reg[0x1F] = (uint8_t)(pa >> 12); env_reg[0x20] = (uint8_t)(pa >> 4); env_reg[0x21] = (uint8_t)((pa & 0xF) << 4);
    env_reg[0x22] = (uint8_t)(ta >> 12); env_reg[0x23] = (uint8_t)(ta >> 4); env_reg[0x24] = (uint8_t)((ta & 0xF) << 4);
    env_reg[0x25] = (uint8_t)(ha >> 8); env_reg[0x26] = (uint8_t)ha;
    if (!senv.env_never_ready)
        env_reg[0x1D] |= 0x80;                          /* new_data_0 */
    env_reg[0x1D] &= (uint8_t)~0x20;                    /* measuring done */
    env_reg[0x74] &= (uint8_t)~0x03;                    /* back to sleep */
    env_measuring = 0;
    sim_env_measurements++;
}

static void env_tick(void)
{
    if (env_measuring && sim_us >= env_done_us)
        env_measure_done();
}

static void env_write(uint8_t reg, uint8_t val)
{
    env_reg[reg] = val;
    if (reg == 0x70)
        sim_env_heat_off = (val >> 3) & 1;
    if ((reg == 0x71 && (val & 0x30)) || (reg >= 0x5A && reg <= 0x6D))
        sim_env_heat_writes++;                          /* run_gas, or a heater's resistance or wait */
    if (reg == 0x74 && (val & 0x03) == 0x01) {          /* forced mode: measure */
        env_measuring = 1;
        env_done_us = sim_us + 20000;
        env_reg[0x1D] = (uint8_t)((env_reg[0x1D] & ~0x80) | 0x20);
    }
}

static int env_access(const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn)
{
    env_tick();
    if (wn == 1)
        env_ptr = w[0];
    for (int i = 0; i + 1 < wn; i += 2)                 /* register, value pairs */
        env_write(w[i], w[i + 1]);
    for (int i = 0; i < rn; i++) {
        uint8_t a = (uint8_t)(env_ptr + i);
        r[i] = a == 0xD0 ? (senv.wrong_id[SIM_S_ENV] ? 0x60 : 0x61) : a == 0xF0 ? (uint8_t)senv.env_variant : env_reg[a];
    }
    return I2CM_DONE;
}

/* ---- the IMU ------------------------------------------------------------------------------------------------------ */
static uint8_t imu_reg[128], imu_ptr;

void sim_imu_power_cycle(void)
{
    memset(imu_reg, 0, sizeof imu_reg);
    imu_reg[0x12] = 0x04;                               /* CTRL3_C: IF_INC */
}

static void imu_outputs(void)
{
    static const double acc_lsb[4] = { 0.061, 0.488, 0.122, 0.244 }, gyro_lsb[4] = { 8.75, 17.5, 35.0, 70.0 };
    double t = sim_us / 1e6;
    int xl_on = (imu_reg[0x10] >> 4) != 0, g_on = (imu_reg[0x11] >> 4) != 0;
    double al = acc_lsb[(imu_reg[0x10] >> 2) & 3], gl = gyro_lsb[(imu_reg[0x11] >> 2) & 3] / 1000.0;
    int16_t tr = (int16_t)lround((senv.imu_t_c - 25.0) * 256.0);
    imu_reg[0x20] = (uint8_t)tr;
    imu_reg[0x21] = (uint8_t)((uint16_t)tr >> 8);
    for (int a = 0; a < 3; a++) {
        double mg = senv.acc_mg[a] + senv.vib_mg * sin(2.0 * 3.14159265358979 * (senv.vib_hz * t + a / 3.0));
        long ar = xl_on ? lround(mg / al) : 0, gr = g_on ? lround(senv.gyro_dps[a] / gl) : 0;
        if (ar > 32767) ar = 32767;
        if (ar < -32768) ar = -32768;
        if (gr > 32767) gr = 32767;
        if (gr < -32768) gr = -32768;
        imu_reg[0x22 + 2 * a] = (uint8_t)gr;
        imu_reg[0x23 + 2 * a] = (uint8_t)((uint16_t)gr >> 8);
        imu_reg[0x28 + 2 * a] = (uint8_t)ar;
        imu_reg[0x29 + 2 * a] = (uint8_t)((uint16_t)ar >> 8);
    }
}

static int imu_access(const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn)
{
    if (wn >= 1)
        imu_ptr = w[0];
    int inc = (imu_reg[0x12] >> 2) & 1;
    for (int i = 1; i < wn; i++) {                      /* a write: consecutive registers with IF_INC */
        uint8_t a = (uint8_t)(imu_ptr + (inc ? i - 1 : 0));
        if (a == 0x10 || a == 0x11 || a == 0x12)
            imu_reg[a] = w[i];
    }
    if (rn) {
        imu_outputs();
        sim_imu_reads++;
    }
    for (int i = 0; i < rn; i++) {
        uint8_t a = (uint8_t)(imu_ptr + (inc ? i : 0));
        r[i] = a == 0x0F ? (senv.wrong_id[SIM_S_IMU] ? 0x6B : 0x6C) : (a < 128 ? imu_reg[a] : 0);
    }
    return I2CM_DONE;
}

/* ---- the 16-bit converters' pins (sim_adc16.c's model; DroneChirp-ECP5, docs/INTERFACES.md 4.2) ------------------- */
#ifdef SENS_ADC16
void sim_adc16_pins(int dev, sim_a16_pins_t *p)
{
    memset(p, 0, sizeof *p);
    p->avdd_mv = env.v3v3_rf_mv;
    p->temp_c = senv.a16_temp_c[dev];
#ifdef ADC16_PER_LANE
    /* a converter a lane: +3V3_RF, 100 k, the thermistor (AIN0 above it, AIN1 = REFP below), 200 k to GND; AIN2 the
     * lane's tap, AIN3 its detector */
    int lane = dev;
    double rn = senv.ntc_short[lane] ? 0.0
              : 10000.0 * exp(3434.0 * (1.0 / (senv.ff_temp_c[lane] + 273.15) - 1.0 / 298.15));
    double i_ma = senv.ntc_open[lane] ? 0.0 : p->avdd_mv / (100000.0 + rn + 200000.0);
    p->refp_mv = i_ma * 200000.0;
    p->ain_mv[1] = p->refp_mv;
    p->ain_mv[0] = senv.ntc_open[lane] ? p->avdd_mv : i_ma * (200000.0 + rn);
    p->ain_mv[2] = senv.cml_ff_mv[lane] / 2.0;
    p->ain_mv[3] = env.det_mv[lane];
#else
    /* rp13: U412 alone: AIN0 DET_A, AIN1 DET_B, AIN2 and AIN3 the two taps; REFP/REFN open */
    p->ain_mv[0] = env.det_mv[0];
    p->ain_mv[1] = env.det_mv[1];
    p->ain_mv[2] = senv.cml_ff_mv[0] / 2.0;
    p->ain_mv[3] = senv.cml_ff_mv[1] / 2.0;
#endif
}
#endif

/* ---- the bus ------------------------------------------------------------------------------------------------------ */
int sim_sensors_access(uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn, int *state)
{
    int dev = -1;
#ifdef SENS_ADC16
    if (sim_adc16_access(addr7, w, wn, r, rn, state))
        return 1;
#endif
    if (addr7 == SENS_ADC_ADDR) dev = SIM_S_ADC;
#ifdef SENS_CC_ADDR
    else if (addr7 == SENS_CC_ADDR) dev = SIM_S_CC;
#endif
    else if (addr7 == SENS_ENV_ADDR) dev = SIM_S_ENV;
    else if (addr7 == SENS_IMU_ADDR) dev = SIM_S_IMU;
    else
        for (int k = 0; k < SENS_TMPX_N; k++)
            if (addr7 == tmpx_addr[k])
                dev = SIM_S_TMPX0 + k;
    if (dev < 0)
        return 0;
    if (senv.nak[dev]) {
        *state = I2CM_ERR;
        return 1;
    }
    if (dev == SIM_S_ADC || dev == SIM_S_CC) {
        if (senv.wrong_id[dev]) {                       /* something else: SYSTEM_STATUS bit 7 reads 0 */
            for (int i = 0; i < rn; i++)
                r[i] = 0;
            *state = I2CM_DONE;
            return 1;
        }
        *state = adc_access(dev == SIM_S_CC, w, wn, r, rn);
    } else if (dev == SIM_S_ENV) {
        *state = env_access(w, wn, r, rn);
    } else if (dev == SIM_S_IMU) {
        *state = imu_access(w, wn, r, rn);
    } else {
        *state = tmpx_access(dev - SIM_S_TMPX0, w, wn, r, rn);
    }
    return 1;
}

int sim_sensors_general_call(const uint8_t *w, uint8_t wn)
{
    int any = 0;
    if (wn < 1 || w[0] != 0x06)
        return 0;
    for (int k = 0; k < SENS_TMPX_N; k++)
        if (!senv.nak[SIM_S_TMPX0 + k]) {
            tmpx_reset_us[k] = sim_us;                  /* the TMP1075s answer the general call (7.3.2.7) */
            any = 1;
        }
    if (!senv.nak[SIM_S_ADC]) {
        sim_adc_power_cycle();                          /* the ADC too: a general call, then 06h (7.4.1) */
        any = 1;
    }
#ifdef SENS_CC_ADDR
    if (!senv.nak[SIM_S_CC]) {
        sim_cc_adc_power_cycle();                       /* and the CC lines' */
        any = 1;
    }
#endif
#ifdef SENS_ADC16
    if (sim_adc16_general_call(w, wn))                  /* and the ADS112C04s (8.5.1.6) */
        any = 1;
#endif
    return any;
}

void sim_sensors_reset(void)
{
    memset(&senv, 0, sizeof senv);
    senv.adc_ads7128 = SENS_ADC_PART == SENS_ADC_ADS7128;   /* the part sensors_config.h says is fitted */
    senv.adc_mv[SENS_ADC_CH_VTUNE] = 1500.0;
    senv.adc_mv[SENS_ADC_CH_DET_REF] = 628.0;           /* the ADL5904 at -18 dBm: 36.5 x (-18 + 35.2) mV */
    senv.adc_mv[SENS_ADC_CH_DET_CLK] = 701.0;           /* -16 dBm */
    for (int ch = 0; ch < 8; ch++)
        if (ch != SENS_ADC_CH_VTUNE && ch != SENS_ADC_CH_DET_REF && ch != SENS_ADC_CH_DET_CLK)
            senv.adc_mv[ch] = 100.0 * (ch + 1);
    for (int k = 0; k < 8; k++)
        senv.tmpx_c[k] = 30.0 + 2.5 * k;
    senv.env_t_c = 21.5;
    senv.env_rh = 45.0;
    senv.env_p_pa = 95000.0;
    senv.env_variant = 1;
    senv.acc_mg[2] = 1000.0;                            /* lying flat: 1 g on Z */
    senv.imu_t_c = 31.0;
    senv.cml_ff_mv[0] = 2531.0;                         /* U406's 2.54 V less a little copper, lane B's a little more */
    senv.cml_ff_mv[1] = 2523.0;
    senv.ff_temp_c[0] = 65.0;
    senv.ff_temp_c[1] = 64.2;
    for (int k = 0; k < 4; k++)
        senv.a16_temp_c[k] = 64.0 - 0.5 * k;
#ifdef SENS_ADC16
    sim_adc16_reset();
#endif
    sim_env_heat_writes = sim_env_measurements = sim_imu_reads = sim_adc_conversions = sim_cc_conversions = 0;
    sim_cc_config_writes = 0;
    sim_env_heat_off = 0;
    sim_adc_power_cycle();
    sim_cc_adc_power_cycle();
    memset(tmpx_ptr, 0, sizeof tmpx_ptr);
    for (int k = 0; k < 8; k++)
        tmpx_reset_us[k] = sim_us;
    memset(env_reg, 0, sizeof env_reg);
    env_cal_load();
    env_ptr = 0;
    env_measuring = 0;
    sim_imu_power_cycle();
    imu_ptr = 0;
}
