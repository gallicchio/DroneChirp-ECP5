/* sensors_config.h - DroneChirp-ECP5: the addresses and channel map of the telemetry additions on the sensors' bus
 * (docs/TELEMETRY.md items 2-7; docs/INTERFACES.md 4 and 4.1, the board agent's map of 2026-11-25).  src/sensors.c is
 * the same file in DroneChirp-TXR's firmware; only this header differs between the two boards. */
#ifndef SENSORS_CONFIG_H
#define SENSORS_CONFIG_H

#define SENS_BOARD "DroneChirp-ECP5"

/* the slow ADC: TI ADS7128 U1407 at 0x17 (ADDR to DECAP).  The driver also takes the TLA2528 (the pod's), whose
 * register map is the ADS7128's core; it tells them apart by register 20h (ADS7128 HYSTERESIS_CH0, reset F0h; the
 * TLA2528 reads 0 past its map).  AVDD = +3V3 is the reference: 0.81 mV a step. */
#define SENS_ADC_ADDR 0x17
#define SENS_ADC_PART 2                 /* the part fitted (sensors.h SENS_ADC_*): 2 ADS7128, 1 TLA2528 */
#define SENS_ADC_CH_MASK 0xFFu          /* the channels read: AIN0-AIN7 */
#define SENS_ADC_CH_VTUNE 0             /* ADC_VTUNE: the LMX2572's Vtune through 100 k, a TLV9001 follower, 1 k / 1 nF */
#define SENS_ADC_CH_DET_REF 1           /* DET_REF: ADL5904 U1404 on the reference after the 6 dB pad (220 ohm tap) */
#define SENS_ADC_CH_DET_CLK 2           /* DET_CLK: ADL5904 U1405 on the first fan-out's spare Q3 (the 5 GHz clock) */
/* AIN3 ADC_FTUNE (the MC100EP196B's FTUNE node through 10 k, about 1.65 V); AIN4-AIN7 spares on test pads */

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
