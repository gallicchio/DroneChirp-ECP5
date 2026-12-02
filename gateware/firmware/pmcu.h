/* The pod's STM32 pMCU on the FPGA's I2C (DroneChirp-TXR docs/INTERFACES.md 3.1-3.6): two-byte sub-addresses,
 * high byte first, 1-32 bytes a transaction; the pod's registers at 0x4000 + offset, little-endian. */
#ifndef PMCU_H
#define PMCU_H
#include <stdint.h>
#define POD_BASE        0x4000
#define POD_ID_VALUE    0x44434852u   /* "DCHR" */
#define POD_ID          0x00
#define POD_STATUS      0x06
#define POD_CONTROL     0x08
#define POD_BAND        0x5A
#define POD_BAND_DRIVEN 0x5C
#define POD_ATTEN_A     0x10
#define POD_ATTEN_B     0x12
#define POD_ATTEN_MAX   127           /* 31.75 dB, the power-up value (INTERFACES_POD.md 3.2) */
#define POD_CONTROL_OUTPUT_EN 0x0001
#define POD_MAX_XFER    32
int pod_read(unsigned sub, uint8_t *buf, unsigned n);       /* any length: split into 32-byte transfers */
int pod_write(unsigned sub, const uint8_t *buf, unsigned n);
int pod_read16(unsigned off, uint16_t *v);
int pod_write16(unsigned off, uint16_t v);
int pod_output_enable(int on);                                /* CONTROL[0], read-modify-write */
int pod_band(unsigned mask, unsigned code, uint16_t *band, uint16_t *driven);   /* waits for BAND_DRIVEN */
int pod_band_value(uint16_t v, uint16_t *driven);            /* BAND as a whole (both channels), then wait */
int pod_pll_locked(void);                                     /* STATUS[0]: 1 locked, 0 not, -1 no answer */
int delay_enable_checked(int how);                            /* the DELAY command's enable (tools/proto.py) */

/* DroneChirp-ECP5's read-only block (docs/INTERFACES.md 3.1, 0x4100-0x412D): POWER_SOURCE, USB_CC, HEATER_CAP_MW,
 * SOURCE_CAP_MW, CC_MV[2], RAIL_BAD, FAULTS2, then RAILX_MV[7] at +0x10 and RAILX_MA[7] at +0x20 (VIN, VBUS, +1V2,
 * +1V2_VCCA, +2V5, +5V_BUCK, +3V3_DLY).  Polled once a second from the main loop, with STATUS, into a cache. */
#define POD_POWER_BLOCK 0x100
#define POD_POWER_BYTES 46
#define POD_CONTROL_ALERT_USB 0x0400  /* CONTROL[10]: ALERT_LATCH takes STATUS[13] (heaters limited by USB-C); it was
                                       * "ALERT_N on STATUS[13]" until the pin went (2026-11-27) */
struct pod_power {
	uint8_t raw[POD_POWER_BYTES];
	uint16_t status;                  /* the pMCU's STATUS (0x06) at the same poll */
	uint32_t t_us;                    /* when it was read */
	int valid;
};
void pod_power_poll(void);
const struct pod_power *pod_power_cache(void);
int pod_reset(uint32_t *relock_ms);   /* a PMCU_NRST pulse, then the delay chip's rule again (below); ST_BUSY, and no
                                         reset, while BOOT_OPT says WAITING (pod_reset_allowed) */
int pod_alert_usb_limit(int on);      /* CONTROL[10] */

/* BOOT_OPT (0x78, the pMCU's firmware 1.0: its regs.h): [0] nBOOT_SEL [1] nBOOT1 [2] nBOOT0 [3] the BOOT0 pin, [7:4]
 * the option write's state, [8] OPTVERR, [12] HEAT_ARM driven, [13] WDT_EN driven.  While the state is WAITING the
 * pMCU is about to write its option bytes, and a reset in the middle of that write can leave it unrecoverable (read
 * protection level 1 and boot from flash forced: RM0444 3.4.2): nothing here resets it then. */
#define POD_BOOT_OPT          0x78
#define POD_BOOT_OPT_STATE(v) (((v) >> 4) & 0xFu)
#define POD_BOOT_OPT_WAITING  1
#define POD_BOOT_OPT_NBOOT_SEL 0x0001
#define POD_BOOT_OPT_WDT_EN   0x2000
#define POD_BOOT_KEY          0x1E    /* 0xB007: the pMCU's firmware jumps to its ROM bootloader */
#define POD_BOOT_KEY_ROM      0xB007
#define POD_VERSION           0x04
int pod_boot_opt(uint16_t *v);        /* a fresh read (also cached) */
int pod_reset_allowed(void);          /* 1 unless BOOT_OPT says WAITING, now or (if it does not answer) at the last read
                                         within 10 s.  Polled at 1 Hz with the power block */
uint16_t pod_boot_opt_cached(int *valid);
/* the delay chip around a pMCU reset: undriven before, driven again (with the word it had) once the pMCU's PLL is
 * locked again; CONTROL[10] as configured */
void pod_quiesce(void);
int pod_resume(uint32_t t0_us, uint32_t *relock_ms);

/* The FPGA's watchdog enable (rp15): WDT_EN, the pMCU's PA0, driven from its CONTROL[13]; at power-up CONTROL[13] is
 * the stored CAL_WDT_ARM (CAL + 0x28, 0001h = armed); CONTROL[15] saves the CAL block (the pMCU's regs.h). */
#define POD_CTL_WDT_EN        0x2000
#define POD_CTL_CAL_SAVE      0x8000
#define POD_CTL_SELF_CLEARING 0x8018  /* [3] PLL_REPROG, [4] PLL_SYNC, [15] CAL_SAVE: never written back as read */
#define POD_CAL               0x80
#define POD_CAL_WDT_ARM       (POD_CAL + 0x28)
int pod_wdt_arm(int on, int save);    /* CONTROL[13]; save: CAL_WDT_ARM too, and CAL_SAVE */
int pod_wdt_read(uint16_t *control, uint16_t *boot_opt, uint16_t *cal_arm);

/* The pMCU's alerts (2026-11-27, the coordinator's item 4, A1: the ALERT_N ball and its pull-up are gone).  Polled from
 * the main loop every POD_ALERT_POLL_US: STATUS (0x4006) and ALERT_LATCH (0x401A).  The pMCU latches what ALERT_N
 * showed (its CONTROL[8]-[11] now say which optional events the latch takes), so a non-empty latch is an alert.  Each
 * poll that finds bits there collects them and clears them (writing them back: the register's write-1-to-clear); a
 * condition that lasts is latched again at once and found again by the next poll, so "active" stays set and the count
 * moves only when an alert begins (a poll finding bits after one that found none), as ALERT_N's falling edges did. */
#define POD_ALERT_LATCH   0x1A
#define POD_ALERT_POLL_US 100000      /* 10 Hz: two 2-byte reads, about 1.1 ms of the bus at 100 kHz */
struct pod_alert {
	uint16_t status, latch;           /* STATUS and ALERT_LATCH at the last poll that was answered */
	uint16_t bits;                    /* the latch bits collected since the last pod_alert_clear(), STATUS positions */
	uint16_t count;                   /* alerts begun (wraps) */
	uint8_t active;                   /* the last answered poll found the latch non-empty: ALERT_N would be low */
	uint8_t seen;                     /* an alert since the last pod_alert_clear() */
	uint8_t answered;                 /* the last poll was answered */
	uint32_t t_us;                    /* when the last answered poll was */
};
void pod_alert_poll(void);
const struct pod_alert *pod_alert(void);
uint32_t pod_alert_word(void);        /* the old hw_pod_status() bits: [1] 1 = no alert (ALERT_N high), [2] seen,
                                         [4] the last poll answered, [31:16] the count */
void pod_alert_clear(void);           /* the collected bits and the seen flag (the count stays) */
#endif
