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
#define POD_CONTROL_ALERT_USB 0x0400  /* CONTROL[10]: ALERT_N on STATUS[13] (heaters limited by USB-C) */
struct pod_power {
	uint8_t raw[POD_POWER_BYTES];
	uint16_t status;                  /* the pMCU's STATUS (0x06) at the same poll */
	uint32_t t_us;                    /* when it was read */
	int valid;
};
void pod_power_poll(void);
const struct pod_power *pod_power_cache(void);
int pod_reset(uint32_t *relock_ms);   /* a PMCU_NRST pulse, then the delay chip's rule again (below) */
int pod_alert_usb_limit(int on);      /* CONTROL[10] */
#endif
