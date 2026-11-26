/* tmp117.h - the four TMP117 temperature sensors on I2C2. */
#ifndef TMP117_H
#define TMP117_H
#include <stdint.h>

#define TMP117_N 4      /* U505-U508 at 0x48-0x4B: loops 1-4's sensors (U508 was the PLL's logger) */

void tmp117_init(void);
int tmp117_poll(uint32_t now_ms);           /* non-blocking; 1 when a cycle of four reads has finished */
int tmp117_valid(int k);                    /* has a reading and is not failed */
int tmp117_failed(int k);
int16_t tmp117_c100(int k);                 /* last good reading, 0.01 C, CAL offset applied */
void tmp117_set_offset(int k, int16_t c100);
int16_t tmp117_raw_to_c100(int16_t raw);
uint32_t tmp117_cycles(void);

/* the boot-time EEPROM check (tmp117.c): result per sensor, as reported in TMP117_EEPROM */
enum { TMP117_EE_UNCHECKED = 0, TMP117_EE_OK = 1, TMP117_EE_PROGRAMMED = 2, TMP117_EE_FAILED = 3,
       TMP117_EE_ABSENT = 4 };
int tmp117_ee_result(int k);
int tmp117_ee_done(void);
uint16_t tmp117_ee_want(int ri);            /* 0 Configuration, 1 THigh_Limit, 2 TLow_Limit */
uint16_t tmp117_ee_found(int k, int ri);    /* what the first check read */

#endif
