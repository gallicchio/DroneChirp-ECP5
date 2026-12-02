/* sim_sensors.h - models of the telemetry additions on the sensors' bus (src/sensors.c's chips), for test/sim.c.  The
 * same file on DroneChirp-ECP5 and DroneChirp-TXR; the addresses come from src/sensors_config.h.
 *
 *   TLA2528 / ADS7128   opcodes 10h (register read) and 08h (register write); SYSTEM_STATUS (bit 7 reads 1, BOR set at
 *                       reset and by a general-call reset, cleared by writing 1); CHANNEL_SEL; a read frame converts
 *                       the selected channel: 12 bits of AVDD (env.vdda_mv), D11-D4 then D3-D0 0000.  Register 20h
 *                       reads F0h on the ADS7128, 0 on the TLA2528.  On a board with SENS_CC_ADDR (DroneChirp-ECP5's
 *                       U1204, since 2026-11-27) a second ADS7128 there: AIN0/AIN1 are sim.h's env.cc_mv[0]/[1]
 *   TMP1075 x n         Device ID 7500h; 0 C until the first conversion after a (general-call) reset
 *   BME688 / BME680     its registers (chip ID 61h, variant 01h / 00h), a calibration set, forced mode: a measurement
 *                       done 20 ms after ctrl_meas, its raw values the inverse of the data sheet's floating-point
 *                       compensation for senv's T, P and RH (so the firmware's integer compensation is checked against
 *                       the other formula), new_data set at the end; the gas side records any write that would heat
 *   LSM6DSO             WHO_AM_I 6Ch; CTRL1_XL, CTRL2_G, CTRL3_C as written (reset 00h, 00h, 04h); outputs scaled by the
 *                       configured full scale, zero while powered down; the acceleration is senv.acc_mg plus a sine of
 *                       senv.vib_mg at senv.vib_hz on each axis (phases 0, 1/3, 2/3 of a turn), read at the moment of
 *                       the transaction
 */
#ifndef SIM_SENSORS_H
#define SIM_SENSORS_H
#include <stdint.h>

enum { SIM_S_ADC = 0, SIM_S_ENV = 1, SIM_S_IMU = 2, SIM_S_TMPX0 = 3, SIM_S_CC = SIM_S_TMPX0 + 8,
       SIM_S_A16 = SIM_S_CC + 1,   /* the 16-bit converters (sim_adc16.h), ADC16_ADDRS order: four at most */
       SIM_S_N = SIM_S_A16 + 4 };

typedef struct {
    int adc_ads7128;            /* 1: an ADS7128, 0: a TLA2528 */
    double adc_mv[8];
    double tmpx_c[8];
    double env_t_c, env_rh, env_p_pa;
    int env_variant;            /* 1 BME688, 0 BME680 */
    int env_never_ready;        /* new_data never set */
    double acc_mg[3], gyro_dps[3], imu_t_c;
    double vib_mg, vib_hz;
    int nak[SIM_S_N];
    int wrong_id[SIM_S_N];
    /* the 16-bit converters (sim_adc16.c; netlist rp13: U412 reads DET_A/DET_B, sim.h's env.det_mv[], and both taps;
     * rp14: a converter a lane with its thermistor, tap and detector).  Their supply is env.v3v3_rf_mv */
    double cml_ff_mv[2];        /* +2V5_CML at each transmit flip-flop's VCC pin (U201, U301); each tap is half of it */
    double ff_temp_c[2];        /* the thermistor under each transmit flip-flop (rp14): 10 k, B 3434 K, in the chain
                                 * +3V3_RF, 100 k, the thermistor, 200 k to GND */
    int ntc_open[2], ntc_short[2];
    double a16_temp_c[4];       /* each converter's own temperature */
    double a16_osc;             /* their oscillator's error: a conversion takes 1 + this times its nominal time */
    int a16_stuck[4];           /* 1: its conversions never end */
    int a16_bad_crc[4];         /* this many of its next data reads arrive with a bit flipped */
    int a16_wr_flip[4];         /* 1: its next write of register 0 lands with a MUX bit flipped (once) */
} sens_env_t;
extern sens_env_t senv;

void sim_sensors_reset(void);
/* the sensors' bus: 1 if addr7 is one of these chips (state then holds I2CM_DONE or I2CM_ERR), 0 if not */
int sim_sensors_access(uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn, int *state);
int sim_sensors_general_call(const uint8_t *w, uint8_t wn);     /* 1 if any answered */

/* what the tests look at */
extern uint32_t sim_env_heat_writes;    /* writes that would run the gas heater (run_gas, res_heat_x, gas_wait_x) */
extern int sim_env_heat_off;            /* ctrl_gas_0's heat_off as written */
extern uint32_t sim_env_measurements;
extern uint32_t sim_imu_reads, sim_adc_conversions, sim_cc_conversions;
extern uint32_t sim_cc_config_writes;   /* writes to the CC ADC's DATA_CFG, SEQUENCE_CFG, AUTO_SEQ_CH_SEL */
void sim_imu_power_cycle(void);         /* its control registers back to reset */
void sim_adc_power_cycle(void);
void sim_cc_adc_power_cycle(void);      /* the CC lines' ADC (SENS_CC_ADDR) */
/* the data sheet's floating-point compensation of the model's calibration (for the tests' own check) */
double sim_env_temp_f(uint32_t temp_adc, double *t_fine);

#endif
