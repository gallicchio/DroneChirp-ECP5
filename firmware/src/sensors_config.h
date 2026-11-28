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
