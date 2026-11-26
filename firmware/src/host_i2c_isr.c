/* host_i2c_isr.c - the I2C1 slave interrupt: turns the STM32G0 peripheral's events into the protocol layer's calls.
 *
 * RM0444, "I2C slave mode" with NOSTRETCH = 0 and SBC = 0: every received byte is acknowledged by the hardware;
 * SCL is stretched while ADDR is set, while RXNE holds an unread byte, and while TXIS asks for a byte that has not
 * been written.  The slave transmitter asks for one byte more than the master takes (the reference manual's slave
 * transmitter bus diagram: "wr data4 (not sent)"), so at the end of a read, a byte still in TXDR (TXE = 0) was not
 * sent: the read pointer steps back over it and TXDR is flushed.
 *
 * Nothing here waits: each flag is handled in a few instructions and the handler returns.  The master (the FPGA's
 * I2C, gateware/firmware/hw_soc.c) never sees SCL held for longer than one pass through this function. */
#include "i2c_slave_hw.h"
#include "host_slave.h"

static uint8_t active;      /* a transaction is open (an address matched and no STOP yet) */
static uint8_t reading;     /* ... and it is a read */

static void finish(void)
{
    if (!active)
        return;
    if (reading && !(i2cs_isr_read() & I2CS_ISR_TXE)) {
        host_slave_unsent();
        i2cs_isr_flush_tx();
    }
    host_slave_stop();
    active = 0;
    reading = 0;
}

void host_i2c_isr(void)
{
    for (int guard = 0; guard < 8; guard++) {
        uint32_t isr = i2cs_isr_read();
        if (isr & I2CS_ISR_RXNE) {                  /* first: a data byte that arrived before a STOP or Sr */
            host_slave_rx(i2cs_rxdr_read());
        } else if (isr & I2CS_ISR_STOPF) {
            finish();
            i2cs_icr_write(I2CS_ICR_STOPCF);
        } else if (isr & I2CS_ISR_ADDR) {
            finish();                                /* a repeated START ends the previous transaction */
            reading = (isr & I2CS_ISR_DIR) ? 1 : 0;
            if (reading)
                i2cs_isr_flush_tx();
            host_slave_begin(reading);
            active = 1;
            i2cs_icr_write(I2CS_ICR_ADDRCF);
        } else if (isr & I2CS_ISR_NACKF) {
            i2cs_icr_write(I2CS_ICR_NACKCF);         /* the master's NACK on its last byte: normal */
        } else if (isr & I2CS_ISR_TXIS) {
            i2cs_txdr_write(host_slave_tx());
        } else if (isr & (I2CS_ISR_BERR | I2CS_ISR_ARLO | I2CS_ISR_OVR)) {
            i2cs_icr_write(I2CS_ICR_BERRCF | I2CS_ICR_ARLOCF | I2CS_ICR_OVRCF);
            host_slave_bus_error();
            finish();
        } else {
            return;
        }
    }
}
