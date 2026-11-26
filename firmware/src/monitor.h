/* monitor.h - rail and temperature telemetry on the sensors' I2C bus (sensbus.h; docs/INTERFACES.md 4): four INA3221s,
 * the INA226 and four TMP1075s.
 *
 *   U410  INA3221 at 0x40: ch1 +3V3_PLL, ch2 +3V3_RF, ch3 +2V5_CML, each through 50 mohm (the pod's)
 *   U411  INA3221 at 0x41: ch1 +5V, the board's whole 5 V after the mux (20 mohm, heaters included), ch2 +3V3, the
 *                          board's whole 3.3 V (10 mohm), ch3 +2V8_GNSS (50 mohm)
 *   U510-U513 TMP1075 at 0x4C-0x4F: the cold end, under bank A, under bank B, the far end (monitoring only)
 *   U1309 INA3221 at 0x42: ch1 VBUS (50 mohm), ch2 +1V2 (10 mohm), ch3 +1V2_VCCA (50 mohm)
 *   U1310 INA3221 at 0x43: ch1 +2V5 (50 mohm), ch2 +5V_BUCK (20 mohm), ch3 +3V3_DLY (50 mohm)
 *   U1302 INA226  at 0x44: the drone input, +VIN to +VIN_BUCK (10 mohm), 0-36 V
 *   U1420 INA226  at 0x45: +2V5_SMP, the samplers' and the second fan-out's rail (50 mohm)
 *   U1312 INA226  at 0x46: +5V_HEAT, the heaters alone (their own TPS2121: the drone's 5 V first, else VBUS; 20 mohm)
 * Every bus voltage is read at IN-, the rail itself.  The device indices 0-5 are the pod's, so FAULTS[15:10] keep
 * their meaning; 6-10 report in FAULTS2.  U411 ch1 reads +5V without the heaters, which are on +5V_HEAT.
 */
#ifndef MONITOR_H
#define MONITOR_H
#include <stdint.h>

enum { MON_U410, MON_U411, MON_U510, MON_U511, MON_U512, MON_U513, MON_U1309, MON_U1310, MON_U1302, MON_U1420,
       MON_U1312, MON_NDEV };
/* the monitored rails: 0-4 in the RAIL registers' slot order (the pod's), 5-11 in RAILX's (regs.h) */
enum { MRAIL_5V, MRAIL_3V3_PLL, MRAIL_3V3_RF, MRAIL_2V5_CML, MRAIL_3V3,
       MRAIL_VIN, MRAIL_VBUS, MRAIL_1V2, MRAIL_VCCA, MRAIL_2V5, MRAIL_5V_BUCK, MRAIL_3V3_DLY, MRAIL_2V5_SMP,
       MRAIL_5V_HEAT, MRAIL_N };
#define MON_NTEMP 4

void monitor_init(void);
int monitor_poll(uint32_t now_ms);          /* non-blocking, one bus operation a call; 1 when a cycle has finished */
int monitor_ok(int dev);                    /* identified by its ID registers, answering, not failed */
int monitor_fault(int dev);                 /* not answering, a wrong ID, or failed (3 bad cycles; 8 good clear it) */
int monitor_rail_dev(int r);                /* the chip that reads rail r */
int monitor_rail_valid(int r);
int32_t monitor_rail_mv(int r);             /* bus voltage, read at IN-: the rail itself */
int32_t monitor_rail_ma(int r);             /* shunt voltage / shunt */
int monitor_gnss_valid(void);               /* U411 answers */
int32_t monitor_gnss_mv(void);              /* +2V8_GNSS, bus voltage at IN- (the rail itself) */
int32_t monitor_gnss_ma(void);              /* its current, signed */
int monitor_temp_valid(int k);
int16_t monitor_temp_c100(int k);           /* TMP1075 k (U510 + k), 0.01 C */
uint32_t monitor_cycles(void);
uint32_t monitor_read_ms(int dev);          /* when the device's readings were last renewed (hw_millis) */
uint16_t monitor_ina_config_seen(int dev);  /* an INA's configuration register as last read (before any rewrite) */

#endif
