/* A model of the STM32G071's ROM bootloader on I2C (ST AN4221 framing, AN2606 48: 7-bit 0x51), for hw_sim.c. */
#ifndef STM32_BL_H
#define STM32_BL_H
#include <stdint.h>

#define BLM_FLASH_BASE 0x08000000u
#define BLM_FLASH_SIZE (128u << 10)
#define BLM_PAGE 2048u
extern uint8_t blm_flash[BLM_FLASH_SIZE];   /* the pMCU's flash; page 63 (0x0801F800) is its CAL block */
extern int blm_version;                      /* Get's protocol version: 0x12 (V1.2, 18 commands) or 0x11 (17) */
struct blm_stats {
	uint32_t frames, nacks, busy, proto_errors, overreads, timeouts, long_stretch;
	uint32_t erased_pages, cal_touched, mass_erases, written, gos;
};
extern struct blm_stats blm;

void blm_enter(void);                        /* the bootloader starts (a reset into it, BOOT_KEY, an empty flash) */
int blm_write(const uint8_t *b, unsigned n); /* a host write frame: 0, or -1 if the address is not acknowledged */
int blm_read(uint8_t *b, unsigned n);        /* a host read frame */
int blm_flash_valid(void);                   /* the first word is not erased */

/* hw_sim.c's side */
extern uint64_t vt_us;
void sim_blm_go(void);                       /* Go 0x08000000 was acknowledged: the image runs */
void sim_blm_timeout(void);                  /* the I2C time-out between two frames of a command: a system reset */
#endif
