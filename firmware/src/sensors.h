/* sensors.h - the telemetry additions on the sensors' bus (docs/TELEMETRY.md items 2-7): the slow ADC (TI TLA2528 or
 * ADS7128) with Vtune and two ADL5904 detectors, extra TMP1075s, a Bosch BME688 (or BME680) and an ST LSM6DSO.  The
 * same module on DroneChirp-ECP5 and DroneChirp-TXR; each board's addresses and channel map are in sensors_config.h.
 *
 * Its readings are served at sub-addresses 0x4200 + offset (the same on both boards), read-only, little-endian, 8000h
 * (8000 0000h for the 32-bit pressure) while a chip is missing or failed:
 *
 *   0x00 SENS_ALARM     [0] Vtune outside SENS_VTUNE_MIN_MV..MAX_MV, [1] DET_REF, [2] DET_CLK outside their windows;
 *                       held two slow cycles either way; [3] a 16-bit converter's channel outside its window (adc16.h
 *                       A16_ALARM says which; always 0 on a board without SENS_ADC16)
 *   0x02 SENS_FAULTS    [0] the ADC, [1] the BME68x, [2] the IMU, [3] the CC lines' ADC (SENS_CC_ADDR: DroneChirp-ECP5's
 *                       U1204; always 0 on a board without one), [4 + k] 16-bit converter k (adc16.h: the ADS112C04s,
 *                       ADC16_ADDRS order; always 0 without SENS_ADC16), [8 + k] extra TMP1075 k: missing or failed
 *   0x04 SENS_INFO      [1:0] the ADC: 0 not yet seen, 1 TLA2528, 2 ADS7128; [2] the environment sensor is a BME688
 *                       (variant 01h; 0 a BME680); [11:8] SENS_TMPX_N
 *   0x06 IMU_SAMPLES    acceleration samples in the last vibration window (about 50: 50 Hz over 1 s)
 *   0x08 SENS_CYCLES    slow cycles completed (wraps)
 *   0x10 ADC_MV[0..7]   signed mV, each channel (8000h for a channel outside SENS_ADC_CH_MASK); the channel
 *                       SENS_ADC_CH_EXT, if the board defines one, holds the board's own reading (sensors_ext_mv())
 *   0x20 VTUNE_MV       signed mV: the channel SENS_ADC_CH_VTUNE
 *   0x22 DET_REF_CDBM   signed 0.01 dBm at the detector: VRMS / slope + intercept (CAL, or 36.5 mV/dB and -35.2 dBm)
 *   0x24 DET_CLK_CDBM
 *   0x28 TEMPX2[0..7]   signed 0.01 C: the extra TMP1075s in SENS_TMPX_ADDRS order
 *   0x38 ENV_T_C100     signed 0.01 C
 *   0x3A ENV_RH_C100    0.01 %RH
 *   0x3C ENV_P_PA       32 bits: pressure, Pa
 *   0x40 ACC_MG[0..2]   signed mg, X Y Z (+-8 g range)
 *   0x46 GYRO_DDPS[0..2] signed 0.1 dps, X Y Z (+-1000 dps range)
 *   0x4C IMU_T_C100     signed 0.01 C: the IMU's own temperature
 *   0x4E VIB_RMS_MG     mg: the acceleration's RMS about its mean over the last second, the three axes together
 *   0x50 VIB_AXIS_MG[0..2] mg: each axis's
 */
#ifndef SENSORS_H
#define SENSORS_H
#include <stdint.h>
#include "sensors_config.h"

#define SENS_SUB_BASE   0x4200u
#define SENS_SIZE       0x60
#define SENS_ALARM      0x00
#define SENS_FAULTS     0x02
#define SENS_INFO       0x04
#define SENS_IMU_SAMPLES 0x06
#define SENS_CYCLES     0x08
#define SENS_ADC_MV     0x10
#define SENS_VTUNE_MV   0x20
#define SENS_DET_REF_CDBM 0x22
#define SENS_DET_CLK_CDBM 0x24
#define SENS_TEMPX2     0x28
#define SENS_ENV_T      0x38
#define SENS_ENV_RH     0x3A
#define SENS_ENV_P      0x3C
#define SENS_ACC_MG     0x40
#define SENS_GYRO_DDPS  0x46
#define SENS_IMU_T      0x4C
#define SENS_VIB_RMS    0x4E
#define SENS_VIB_AXIS   0x50

#define SA_VTUNE    (1u << 0)
#define SA_DET_REF  (1u << 1)
#define SA_DET_CLK  (1u << 2)
#define SA_ADC16    (1u << 3)
#define SF_ADC      (1u << 0)
#define SF_ENV      (1u << 1)
#define SF_IMU      (1u << 2)
#define SF_CC       (1u << 3)
#define SF_ADC16(k) (1u << (4 + (k)))
#define SF_TMPX(k)  (1u << (8 + (k)))

enum { SENS_ADC_NONE = 0, SENS_ADC_TLA2528 = 1, SENS_ADC_ADS7128 = 2 };

/* the two detectors' calibration in the CAL block (regs.h's REG_CAL), k = 0 DET_REF, 1 DET_CLK: int16 intercept in
 * 0.01 dBm, uint16 slope in uV/dB.  FFFFh (an erased block) or a zero slope means the default. */
#define SENS_CAL_DET_INTERCEPT(k) (0x1A + 4 * (k))
#define SENS_CAL_DET_SLOPE(k)     (0x1C + 4 * (k))

#define SENS_PERIOD_MS 1000             /* the slow cycle: ADC, TMP1075s, the BME68x */
#define SENS_FIRST_MS 30                /* after the TMP117s' boot check (whose general call resets the TMP1075s) */
#define SENS_IMU_PERIOD_MS 20           /* acceleration samples for the vibration RMS: 50 Hz */
#define SENS_VIB_WINDOW_MS 1000
#define SENS_ENV_WAIT_MS 60             /* a forced BME68x measurement (T x2, P x4, H x1: about 19 ms) before the read */

void sensors_init(void);
/* non-blocking, one bus operation a call (sensbus.h); vdda_mv is +3V3 (the ADC's reference), cal the CAL block */
void sensors_poll(uint32_t now_ms, uint32_t vdda_mv, const uint8_t *cal);
uint16_t sensors_alarm(void);
uint16_t sensors_faults(void);
uint8_t sensors_read_byte(uint16_t off);    /* the block at SENS_SUB_BASE, for the host's I2C (its snapshot) */
uint16_t sensors_get16(uint16_t off);
int sensors_tmpx_c100(int k, int16_t *t);   /* extra TMP1075 k (SENS_TMPX_ADDRS order): 1 and its 0.01 C if answering */
uint32_t sensors_cycles(void);
#ifdef SENS_ADC_CH_EXT
/* ADC_MV[SENS_ADC_CH_EXT], for a board that reads that signal elsewhere (DroneChirp-ECP5: FTUNE on the pMCU's PA6);
 * ok 0 publishes 8000h */
void sensors_ext_mv(int ok, int32_t mv);
#endif
#ifdef SENS_CC_ADDR
/* the CC lines' ADC (SENS_CC_ADDR), read every SENS_CC_PERIOD_MS: once after each reading, 1 and both lines in mV
 * (SENS_CC_CH_CC1, _CC2); 2 when that reading failed or the chip is missing or failed (mv 0, 0); 0 when nothing is
 * new */
int sensors_cc_take(uint32_t mv[2]);
uint32_t sensors_cc_readings(void);         /* readings completed or failed (wraps), for the tests */
#endif

#endif
