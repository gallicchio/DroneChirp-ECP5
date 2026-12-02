/* sensors_config.h - DroneChirp-ECP5: the addresses and channel map of the telemetry additions on the sensors' bus
 * (docs/TELEMETRY.md items 2-7; docs/INTERFACES.md 4 and 4.1, the board agent's map of 2026-11-25).  src/sensors.c is
 * the same file in DroneChirp-TXR's firmware; only this header differs between the two boards. */
#ifndef SENSORS_CONFIG_H
#define SENSORS_CONFIG_H

#define SENS_BOARD "DroneChirp-ECP5"
#include "config.h"                     /* BOARD_NETLIST */

/* the slow ADC: TI ADS7128 U1407 at 0x17 (ADDR to DECAP).  The driver also takes the TLA2528 (the pod's), whose
 * register map is the ADS7128's core; it tells them apart by register 20h (ADS7128 HYSTERESIS_CH0, reset F0h; the
 * TLA2528 reads 0 past its map).  AVDD = +3V3 is the reference: 0.81 mV a step. */
#define SENS_ADC_ADDR 0x17
#define SENS_ADC_PART 2                 /* the part fitted (sensors.h SENS_ADC_*): 2 ADS7128, 1 TLA2528 */
#define SENS_ADC_CH_MASK 0xF7u          /* the channels read: AIN0-AIN2 and AIN4-AIN7 (AIN3: SENS_ADC_CH_EXT below) */
#define SENS_ADC_CH_VTUNE 0             /* ADC_VTUNE: the LMX2572's Vtune through 100 k, a TLV9001 follower, 1 k / 1 nF */
#define SENS_ADC_CH_DET_REF 1           /* DET_REF: ADL5904 U1404 on the reference after the 6 dB pad (220 ohm tap) */
#define SENS_ADC_CH_DET_CLK 2           /* DET_CLK: ADL5904 U1405 on the first fan-out's spare Q3 (the 5 GHz clock) */
/* ADC_MV[3] keeps its meaning, ADC_FTUNE (the MC100EP196B's FTUNE node through 10 k, about 1.65 V), from its new source
 * since 2026-11-27 (the coordinator's item 4, F1): the pMCU's own ADC on PA6 (IN6, through R1435), which app.c hands
 * over every scan (sensors_ext_mv()).  U1407's AIN3 is unconnected now and not read; AIN4 (was TELEM_5V_S, a DNP
 * divider, deleted) is unconnected; AIN5-AIN7 are spares on test pads. */
#define SENS_ADC_CH_EXT 3

/* the CC lines' ADC (2026-11-27, the coordinator's item 4, C2): a second ADS7128, U1204 at 0x10 (ADDR: Table 2's 0x10),
 * beside the USB-C (J1201) on the same bus; AVDD = +3V3 its reference, as U1407's (0.81 mV a step).  AIN0 MON_CC1,
 * AIN1 MON_CC2 (each CC through 10 k: R1205, R1206), AIN2-AIN7 unconnected.  U1407's driver (manual mode) reads both
 * lines every SENS_CC_PERIOD_MS for app.c's usb_cc() (CC_MV, USB_CC: config.h CC_*); the pMCU's PA0/PA1 read them
 * before, and they crossed the board's cold slot to get there. */
#define SENS_CC_ADDR 0x10
#define SENS_CC_CH_CC1 0
#define SENS_CC_CH_CC2 1
#define SENS_CC_PERIOD_MS 10            /* one read of 4 bytes, about 0.5 ms at 100 kHz: 5 % of the bus */

/* the 16-bit converters (adc16.h; strategy review A4): TI ADS112C04s in the heated zone, on +3V3_RF, each with its own
 * 2.048 V reference (5 ppm/C typical, 30 at most).  docs/INTERFACES.md 4.2 has the map.  A code is 62.5 uV at gain 1:
 * 0.0017 dB on a detector (the pMCU's 12-bit ADC: 0.022 dB), and 125 uV, 49 ppm, of a rail read through its 2:1 tap.
 * Every level is read at one fixed gain, 1: the converter's gain error differs between gains by up to 0.05 %, which
 * would step a detector reading by up to 0.017 dB.  The CAL offsets are regs.h's CAL_DET_INTERCEPT(c) and
 * CAL_DET_SLOPE(c): the output detectors' own, the ones the pMCU's 12-bit readings of the same pins use (app.c
 * checks the numbers).
 * BOARD_NETLIST says which netlist the build is for (config.h):
 *   13  rp13 (frozen 2026-12-01): one converter, U412 at 0x47 (A1 to DVDD, A0 to SCL).  AIN0 DET_A and AIN1 DET_B
 *       (each ADL5904's VRMS through 1 k, 100 nF at the pin), AIN2 CML_SNS_A and AIN3 CML_SNS_B (+2V5_CML at U201's
 *       and U301's VCC pins, each through 16.9 k / 16.9 k thin film: half the rail), REFP/REFN open.  Also read: the
 *       two taps' difference at gain 8 (15.6 uV of the rail a code), the chip's thermometer and its AVDD / 4;
 *   14  rp14 (Schematic agent 2, 2026-12-01; not frozen when this was written): a converter a lane, wired alike, U412
 *       at 0x47 for lane A and U413 at 0x4F for lane B (A1 and A0 to SCL; the TMP1075 U513 moves to 0x5F for it).
 *       AIN0 - AIN1 is the thermistor under that lane's transmit flip-flop (Murata NCP15XH103F03RC, 10 k, B(25/85)
 *       3434 K) in the chain +3V3_RF, 100 k, the thermistor, 200 k (0.1 %, 25 ppm/C) to GND, with REFP/REFN across the
 *       200 k: R = 200 k x code / (gain x 32768), no excitation current and nothing to wait for.  Gain 64 holds from
 *       59 C up (2.56 k, code 26,840 at 65 C: 0.095 ohm or 1.24 mK a code); colder, the gain follows the reading down
 *       to 1 (about -35 C).  AIN2 is CML_SNS_x and AIN3 DET_x, as rp13's.
 * The taps' alarm window: the rail's own 2.375-2.625 V (config.h RAIL_2V5_*: the NB7V52M's 2.5 V +-5 %) with 75 mV
 * more allowed below it for the copper between the regulator and the pins (U406 is set to 2.54 V; the layout's DC
 * gate allows 1 %, 25 mV).  The detectors get none: a muted channel reads the detector's floor, which is no fault. */
#define SENS_ADC16 1
#define ADC16_CML_MIN_UV 2300000
#define ADC16_CML_MAX_UV 2625000
#define ADC16_CAL_DET_INTERCEPT(c) (0x02 + 4 * (c))
#define ADC16_CAL_DET_SLOPE(c)     (0x04 + 4 * (c))
/* a row: dev, mux, gmin, gmax, bypass, vref, idac, imux, settle_ms, kind, slot, p0, p1, p2, amin, amax */
#define ADC16_ROW_DET(dev, mux, c) \
    { dev, mux, 0, 0, 1, ADC16_REF_INT, 0, 0, 0, A16K_DET, c, ADC16_CAL_DET_INTERCEPT(c), ADC16_CAL_DET_SLOPE(c), 0, 0, 0 }
#define ADC16_ROW_CML(dev, mux, c) \
    { dev, mux, 0, 0, 1, ADC16_REF_INT, 0, 0, 0, A16K_RAIL, c, 2, 1, 0, ADC16_CML_MIN_UV, ADC16_CML_MAX_UV }
#define ADC16_ROW_NTC(dev, c) \
    { dev, A16M_0_1, 0, 6, 0, ADC16_REF_EXT, 0, 0, 0, A16K_NTC, c, 200000, 10000, 3434, 0, 0 }
#define ADC16_ROW_TEMP(dev) { dev, A16M_SHORT, 0, 0, 1, ADC16_REF_INT, 0, 0, 0, A16K_TEMP, dev, 0, 0, 0, 0, 0 }
#define ADC16_ROW_AVDD(dev) { dev, A16M_AVDD4, 0, 0, 1, ADC16_REF_INT, 0, 0, 0, A16K_AVDD, dev, 0, 0, 0, 0, 0 }
#if BOARD_NETLIST >= 14
#define ADC16_PER_LANE 1                /* a converter a lane, with its NTC (the tests' model: test/sim_sensors.c) */
#define ADC16_N 2
#define ADC16_ADDRS { 0x47, 0x4F }      /* U412 lane A, U413 lane B */
#define ADC16_NCH 10
#define ADC16_CHANNELS { \
    ADC16_ROW_NTC(0, 0), ADC16_ROW_CML(0, A16M_AIN2, 0), ADC16_ROW_DET(0, A16M_AIN3, 0), \
    ADC16_ROW_TEMP(0), ADC16_ROW_AVDD(0), \
    ADC16_ROW_NTC(1, 1), ADC16_ROW_CML(1, A16M_AIN2, 1), ADC16_ROW_DET(1, A16M_AIN3, 1), \
    ADC16_ROW_TEMP(1), ADC16_ROW_AVDD(1) }
enum { ADC16_CH_NTC_A = 0, ADC16_CH_CML_A, ADC16_CH_DET_A, ADC16_CH_TEMP_A, ADC16_CH_AVDD_A,
       ADC16_CH_NTC_B, ADC16_CH_CML_B, ADC16_CH_DET_B, ADC16_CH_TEMP_B, ADC16_CH_AVDD_B };
#else
#define ADC16_N 1
#define ADC16_ADDRS { 0x47 }            /* U412 */
#define ADC16_NCH 7
#define ADC16_CHANNELS { \
    ADC16_ROW_DET(0, A16M_AIN0, 0), ADC16_ROW_DET(0, A16M_AIN1, 1), \
    ADC16_ROW_CML(0, A16M_AIN2, 0), ADC16_ROW_CML(0, A16M_AIN3, 1), \
    /* tap A - tap B through the PGA at gain 8: LVL_RAIL_UV[2], +-0.512 V of the rail, no window */ \
    { 0, A16M_2_3, 3, 3, 0, ADC16_REF_INT, 0, 0, 0, A16K_RAIL, 2, 2, 1, 0, 0, 0 }, \
    ADC16_ROW_TEMP(0), ADC16_ROW_AVDD(0) }
enum { ADC16_CH_DET_A = 0, ADC16_CH_DET_B, ADC16_CH_CML_A, ADC16_CH_CML_B, ADC16_CH_CML_DIFF, ADC16_CH_TEMP_A,
       ADC16_CH_AVDD_A };
#endif

/* the extra TMP1075s (item 5), TEMPX2[k] in address order */
#define SENS_TMPX_N 7
#define SENS_TMPX_ADDRS { 0x58, 0x59, 0x5A, 0x5B, 0x5C, 0x5D, 0x5E }
/* U1408 the FPGA, U1409 the PHY, U1410 the 5 V buck, U1411 the 3.3 V buck, U1412 the 1.2 V buck, U1413 the 5 V entry,
 * U1414 the clock section */

#define SENS_ENV_ADDR 0x76              /* Bosch BME688 U1415 (SDO to GND); its gas heater stays off */
#define SENS_IMU_ADDR 0x6A              /* ST LSM6DSO U1416 (SA0 to GND); INT1/INT2 go to the FPGA, unused here */

/* alarm windows (SENS_ALARM): Vtune's healthy range (docs/TELEMETRY.md item 2), and each detector's: the ADL5904's
 * specified range, -30 to +15 dBm at the detector, until the board's levels are measured */
#define SENS_VTUNE_MIN_MV 400
#define SENS_VTUNE_MAX_MV 2800
#define SENS_DET_REF_MIN_CDBM (-3000)
#define SENS_DET_REF_MAX_CDBM 1500
#define SENS_DET_CLK_MIN_CDBM (-3000)
#define SENS_DET_CLK_MAX_CDBM 1500

#endif
