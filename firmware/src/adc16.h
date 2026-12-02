/* adc16.h - the 16-bit converters on the sensors' bus: TI ADS112C04s (SBAS894A), any number of them, each channel
 * described by one row of a table (strategy review A4: the level readout; netlist rp13's U412 on DroneChirp-ECP5, rp14's
 * second one with the thermistors under the transmit flip-flops, and the pod's at its RC3).  The same file on both
 * boards; sensors_config.h holds each board's converters (ADC16_ADDRS) and channels (ADC16_CHANNELS), and a board
 * without SENS_ADC16 compiles none of this.  sensors.c gives it the bus (one operation at a time, sensbus.h).
 *
 * Its readings are served at sub-addresses 0x4300 + offset, read-only, little-endian.  A 16-bit reading is 8000h and a
 * 32-bit one 8000 0000h while its channel has no valid conversion (its converter missing or failed, the conversion
 * discarded, or clipped at full scale):
 *
 *   0x00 A16_FAULTS     [k] converter k (ADC16_ADDRS order) missing or failed: MON_FAIL_COUNT scans in a row with a
 *                       conversion lost; MON_RECOVER_COUNT clean scans clear it.  Also SENS_FAULTS[4 + k], STATUS[14]
 *   0x02 A16_ALARM      [c] channel c (ADC16_CHANNELS order) outside its row's window, held MON_BAD_CYCLES scans either
 *                       way.  Any of them is SENS_ALARM[3], and so STATUS[2]
 *   0x04 A16_INFO       [2:0] converters, [8:4] channels, [15:12] this block's layout (1)
 *   0x06 A16_SCANS      scans completed (wraps): every channel converted once, about a second apart
 *   0x08 A16_VALID      [c] channel c's reading is from the last scan
 *   0x0A A16_OVER       [c] channel c's last conversion sat at either end of its range (7FFFh or 8000h): a gain too
 *                       high, an open input, a thermistor colder than its range
 *   0x0C A16_ERRORS     conversions discarded (wraps): no acknowledge, a CRC error, a register that read back wrong, a
 *                       conversion counter that is not 1
 *   0x10 A16_GAIN[0..15]   one byte a channel: the gain code its last conversion used (gain = 2^code)
 *   0x20 A16_CODE[0..15]   signed: the last valid conversion's code (no "not valid" value: see A16_VALID)
 *   0x40 A16_UV[0..15]     32 bits, signed uV between the converter's inputs: code x 62.5 uV / gain.  8000 0000h too
 *                          for a channel on another reference (a ratio: use A16_CODE) and for the thermometer
 *   0x80 LVL_DET_MDBM[0..3]   32 bits, signed 0.001 dBm at a detector: V / slope + intercept (the CAL offsets its row
 *                             names; 36.5 mV/dB and -35.2 dBm without)
 *   0x90 LVL_RAIL_UV[0..3]    32 bits, signed uV: a rail, the input times its row's divider ratio
 *   0xA0 LVL_NTC_MC[0..3]     32 bits, signed 0.001 C: a thermistor, 1 / T = 1 / 298.15 K + ln(R / R25) / B
 *   0xB0 LVL_NTC_COHM[0..3]   32 bits, 0.01 ohm: that thermistor's resistance, Rref x code / (gain x 32768)
 *   0xC0 A16_TEMP_C100[0..3]  signed 0.01 C: converter k's own thermometer (0.03125 C a step)
 *   0xC8 A16_AVDD_MV[0..3]    signed mV: converter k's AVDD, four times its (AVDD - AVSS) / 4 monitor ("coarse")
 *   the rest reads 0
 */
#ifndef ADC16_H
#define ADC16_H
#include <stdint.h>
#include "sensors_config.h"

#define ADC16_SUB_BASE   0x4300u
#define ADC16_SIZE       0x100
#define A16_FAULTS       0x00
#define A16_ALARM        0x02
#define A16_INFO         0x04
#define A16_SCANS        0x06
#define A16_VALID        0x08
#define A16_OVER         0x0A
#define A16_ERRORS       0x0C
#define A16_GAIN         0x10
#define A16_CODE         0x20
#define A16_UV           0x40
#define LVL_DET_MDBM     0x80
#define LVL_RAIL_UV      0x90
#define LVL_NTC_MC       0xA0
#define LVL_NTC_COHM     0xB0
#define A16_TEMP_C100    0xC0
#define A16_AVDD_MV      0xC8
#define A16_LAYOUT       1
#define A16_NA32         0x80000000u
#define ADC16_MAX_DEV    4
#define ADC16_MAX_CH     16
#define ADC16_SLOTS      4              /* detectors, rails, thermistors: four of each */

/* a channel's kind: what its row's p0-p2 mean and where its reading is published */
enum {
    A16K_RAW = 0,       /* nothing beyond A16_CODE and A16_UV */
    A16K_DET,           /* an ADL5904's VRMS: LVL_DET_MDBM[slot]; p0, p1 the CAL offsets of its intercept (int16,
                         * 0.01 dBm) and slope (uint16, uV/dB), each used unless erased (FFFFh) or a zero slope */
    A16K_RAIL,          /* a voltage through a divider: LVL_RAIL_UV[slot] = input x p0 / p1 */
    A16K_NTC,           /* a thermistor read against a resistor on REFP/REFN (ADC16_REF_EXT): LVL_NTC_COHM[slot] =
                         * p0 ohm x code / (gain x 32768), LVL_NTC_MC[slot] from p1 = R25 in ohm and p2 = B in K */
    A16K_TEMP,          /* the converter's thermometer (TS = 1): A16_TEMP_C100[dev] */
    A16K_AVDD,          /* its supply monitor (MUX 1101, read at gain 1 whatever is set): A16_AVDD_MV[dev] */
};
/* MUX[3:0] (Table 19) */
enum {
    A16M_0_1 = 0x0, A16M_0_2 = 0x1, A16M_0_3 = 0x2, A16M_1_0 = 0x3, A16M_1_2 = 0x4, A16M_1_3 = 0x5, A16M_2_3 = 0x6,
    A16M_3_2 = 0x7, A16M_AIN0 = 0x8, A16M_AIN1 = 0x9, A16M_AIN2 = 0xA, A16M_AIN3 = 0xB, A16M_REF4 = 0xC,
    A16M_AVDD4 = 0xD, A16M_SHORT = 0xE,
};
enum { ADC16_REF_INT = 0, ADC16_REF_EXT = 1, ADC16_REF_AVDD = 2 };     /* VREF[1:0] (Table 20) */

/* one channel.  gmin..gmax are gain codes (gain 2^code): equal, the gain is fixed; apart, it follows the reading (down
 * when a conversion passes 15/16 of full scale, up when it falls under 7/16), which suits a thermistor and does not
 * suit a level: the converter's gain error differs from gain to gain by up to 0.05 % (0.1 % at 64 and 128), which is
 * a step of up to 0.017 dB in a detector reading.  bypass = 1 turns the PGA off: required for an input read against
 * AVSS (MUX 1000-1011), and then only gains 1, 2 and 4 exist.  idac and imux go to registers 2 and 3 as they are
 * (IDAC[2:0]; I1MUX << 5 | I2MUX << 2); settle_ms is waited between the configuration and the start. */
typedef struct {
    uint8_t dev;                /* index into ADC16_ADDRS */
    uint8_t mux;                /* A16M_* */
    uint8_t gmin, gmax;
    uint8_t bypass;
    uint8_t vref;               /* ADC16_REF_* */
    uint8_t idac, imux;
    uint8_t settle_ms;
    uint8_t kind;               /* A16K_* */
    uint8_t slot;
    int32_t p0, p1, p2;
    int32_t amin, amax;         /* the alarm's window in the published unit (uV, 0.001 dBm, 0.001 C); equal: none */
} adc16_ch_t;

#define ADC16_PERIOD_MS   1000          /* a scan starts this often (later, if the last one is still running) */
#define ADC16_CONV_MS     54            /* a single-shot conversion at 20 SPS: 51,213 clocks of 1.024 MHz +-2 %, at most
                                         * 51.0 ms from the START's eighth clock; 3 ms more for the ms tick */
#define ADC16_RETRY_MS    3             /* the counter still 0 (not finished): read again, twice, this far apart */
#define ADC16_RETRIES     2

#ifdef SENS_ADC16
void adc16_init(void);
/* the bus operation to start now, if one is due: 1 and the transaction (nothing changes until adc16_done()); 0 none */
int adc16_next(uint32_t now_ms, uint8_t *addr7, const uint8_t **w, uint8_t *wn, uint8_t **r, uint8_t *rn);
/* how that operation ended: 1 completed, 0 not (no acknowledge, a bus error, a start the bus refused) */
void adc16_done(int ok, uint32_t now_ms, const uint8_t *cal);
uint16_t adc16_faults(void);            /* A16_FAULTS */
uint16_t adc16_alarm(void);             /* A16_ALARM */
uint8_t adc16_read_byte(uint16_t off);  /* the block at ADC16_SUB_BASE, for the host's I2C (its snapshot) */
uint32_t adc16_scans(void);
/* the published readings, for the firmware's own use: 1 and the value if valid */
int adc16_det_mdbm(int slot, int32_t *mdbm);
int adc16_rail_uv(int slot, int32_t *uv);
int adc16_ntc_mc(int slot, int32_t *mc);
#endif

#endif
