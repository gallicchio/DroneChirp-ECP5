/* host_slave.h - the host's I2C protocol (the FPGA is the master): two-byte sub-address, high byte first, then data.
 * It is the pod's SYZYGY DNA protocol (DNA spec 2.2-2.3) without the DNA: the registers at 0x4000 + offset, nothing
 * else.  Every other sub-address reads 0xFF and ignores writes. */
#ifndef HOST_SLAVE_H
#define HOST_SLAVE_H
#include <stdint.h>
#include "regs.h"

#define HOST_SUB_REGS    0x4000u   /* 0x4000-0x41FF: the registers (regs.h); 0x4200-0x425F the sensors' block (sensors.h) */
#define HOST_SNAPSHOT    32        /* a read's first 32 bytes come from a copy taken when it starts */

typedef struct {
    uint32_t transactions, bytes_rx, bytes_tx, ignored_writes, short_writes, bus_errors;
} host_stats_t;

void host_slave_init(void);
/* called from host_i2c_isr() */
void host_slave_begin(int read);
void host_slave_rx(uint8_t b);
uint8_t host_slave_tx(void);
void host_slave_unsent(void);
void host_slave_stop(void);
void host_slave_bus_error(void);

uint8_t host_read_byte(uint16_t sub);       /* one byte of the sub-address space, as a read would see it */
const host_stats_t *host_slave_stats(void);

#endif
