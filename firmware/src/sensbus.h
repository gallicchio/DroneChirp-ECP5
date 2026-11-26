/* sensbus.h - the sensors' I2C bus (I2C2, SNS_SCL/SNS_SDA): the four TMP117s (tmp117.c), the rail and temperature
 * telemetry chips (monitor.c), and the slow ADC, extra TMP1075s, BME68x and IMU (sensors.c).  One transaction at a time: whoever starts one owns the bus until it
 * has polled the end (done, error, or SB_TIMEOUT_MS without an end).  A start while another owner holds the bus is
 * refused with SB_TAKEN, and the caller tries again on a later pass. */
#ifndef SENSBUS_H
#define SENSBUS_H
#include <stdint.h>

enum { SB_NONE = 0, SB_TMP117 = 1, SB_MONITOR = 2, SB_SENSORS = 3 };
enum { SB_STARTED = 0, SB_TAKEN = 1, SB_REFUSED = 2 };
#define SB_TIMEOUT_MS 20

void sb_init(void);
int sb_start(int owner, uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn, uint32_t now);
int sb_poll(int owner, uint32_t now);       /* I2CM_BUSY until it ends, then I2CM_DONE or I2CM_ERR (bus released) */
int sb_owner(void);
uint32_t sb_taken_count(void);              /* starts turned away because the other owner held the bus */

#endif
