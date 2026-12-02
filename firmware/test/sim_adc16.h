/* sim_adc16.h - a model of the ADS112C04 (TI SBAS894A), one per entry of ADC16_ADDRS, for test/sim_sensors.c: the 16-bit
 * converters src/adc16.c reads.  The same file on both boards.
 *
 *   commands      RESET 06h, START/SYNC 08h, POWERDOWN 02h, RDATA 1xh, RREG 0010 rrxx, WREG 0100 rrxx + a byte, any
 *                 number of WREGs in one frame (8.5.3); the general call's 06h resets it (8.5.1.6)
 *   registers     four, all 00h after a reset; register 2's bit 7 is DRDY (set by a finished conversion, cleared by
 *                 reading the data)
 *   a conversion  single-shot: starts at START/SYNC, takes Table 12's time for the data rate and mode, times
 *                 1 + senv.a16_osc (the oscillator's error); a WREG meanwhile restarts it (8.5.3.7).  Its result is
 *                 worked out when it ends, from the registers and the inputs as they are then
 *   the counter   8 bits before the data while DCNT is set; counts conversions; zero after a reset and when DCNT goes
 *                 from 0 to 1 (8.3.12)
 *   integrity     CRC[1:0] 01: the bytes again, inverted; 10: CRC-16-CCITT (init FFFFh) of the bytes before it,
 *                 for data and for a register (8.3.13, 8.5.5)
 *   the inputs    MUX 0000-1011 between AIN0-AIN3 and AVSS, the reference monitor, the supply monitor, the shorted
 *                 inputs; gain 1-128; the internal 2.048 V reference, REFP - REFN, or AVDD; the thermometer (TS)
 *   its supply    +3V3_RF (sim.h's env.v3v3_rf_mv): below 2.0 V it does not answer, and it comes up reset
 *   the rules it counts breaches of (sim_a16_illegal): an input read against AVSS with the PGA on (Table 19), an
 *                 external reference under 0.75 V, a START or a register write while a conversion runs, a reserved
 *                 MUX or rate code, a WREG with no byte, an unknown command
 * The pins come from sim.h's and sim_sensors.h's environment through sim_adc16_pins(), by each board's wiring (sim_sensors.c). */
#ifndef SIM_ADC16_H
#define SIM_ADC16_H
#include <stdint.h>

#define SIM_A16_MAX 4
typedef struct {
    double ain_mv[4];           /* AIN0-AIN3 */
    double refp_mv, refn_mv;
    double avdd_mv;
    double temp_c;
} sim_a16_pins_t;

void sim_adc16_reset(void);
/* the board's wiring: converter dev's pins now, from the environment (the board's sim_sensors.c provides it) */
void sim_adc16_pins(int dev, sim_a16_pins_t *p);
/* 1 if addr7 is one of the converters (state then holds I2CM_DONE or I2CM_ERR), 0 if not */
int sim_adc16_access(uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn, int *state);
int sim_adc16_general_call(const uint8_t *w, uint8_t wn);
void sim_adc16_power_cycle(int dev);
uint8_t sim_adc16_reg(int dev, int reg);
int sim_adc16_converting(int dev);      /* 1 while a conversion runs */
/* the code a conversion of these registers would give now (what the tests expect, from the model's own arithmetic) */
int sim_adc16_code(int dev, uint8_t reg0, uint8_t reg1);

extern uint32_t sim_a16_conversions[SIM_A16_MAX];   /* conversions finished */
extern uint32_t sim_a16_frames[SIM_A16_MAX];        /* transactions it acknowledged */
extern uint32_t sim_a16_illegal;                    /* breaches of the data sheet's rules (must stay 0) */
extern uint32_t sim_a16_pga_bypass_reads;           /* conversions against AVSS, PGA off (the legal way) */

#endif
