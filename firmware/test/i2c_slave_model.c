/* i2c_slave_model.c - the STM32G0 I2C peripheral as a slave (RM0444 "I2C slave mode", NOSTRETCH = 0, SBC = 0),
 * with the firmware's host_i2c_isr() as its interrupt handler.
 *
 *   address match      ADDR (+DIR) set, SCL held until the handler clears ADDR; for a read, TXIS then asks for
 *                      the first byte (TXE = 1 after the handler's flush)
 *   byte from master   ACKed by the hardware; RXNE set; SCL held while a previous byte is unread
 *   byte to master     the byte in TXDR moves to the shift register, TXDR empties and TXIS asks at once for the
 *                      next one (so one byte is fetched ahead: RM0444's slave-transmitter diagram, "data4 (not
 *                      sent)"); the master's NACK sets NACKF
 *   STOP               STOPF
 * The interrupt is taken whenever an enabled flag is set; a flag the handler leaves set, or a TXDR write while
 * TXDR is full, counts as a model error (on the chip it would hold SCL low for ever). */
#include <stdio.h>
#include <string.h>
#include "sim.h"
#include "i2c_slave_hw.h"

static struct {
    int enabled;
    uint8_t own;
    uint32_t isr;           /* TXIS RXNE ADDR NACKF STOPF DIR (TXE derived from txdr_full) */
    uint8_t txdr, rxdr;
    int txdr_full;
    uint32_t errors, calls;
    int active, reading;
} m;

#define IRQ_FLAGS (I2CS_ISR_TXIS | I2CS_ISR_RXNE | I2CS_ISR_ADDR | I2CS_ISR_NACKF | I2CS_ISR_STOPF | \
                   I2CS_ISR_BERR | I2CS_ISR_ARLO | I2CS_ISR_OVR)

void i2cs_model_reset(void) { memset(&m, 0, sizeof m); }
void i2cs_model_enable(uint8_t addr7) { m.enabled = 1; m.own = addr7; }
int i2cs_model_addr(void) { return m.enabled ? m.own : 0; }
uint32_t i2cs_model_errors(void) { return m.errors; }
uint32_t i2cs_isr_calls(void) { return m.calls; }

/* --- the registers as the handler sees them --- */
uint32_t i2cs_isr_read(void) { return m.isr | (m.txdr_full ? 0 : I2CS_ISR_TXE); }
void i2cs_isr_flush_tx(void) { m.txdr_full = 0; }
void i2cs_icr_write(uint32_t v)
{
    if (v & I2CS_ICR_ADDRCF) m.isr &= ~(I2CS_ISR_ADDR | I2CS_ISR_DIR);
    if (v & I2CS_ICR_NACKCF) m.isr &= ~I2CS_ISR_NACKF;
    if (v & I2CS_ICR_STOPCF) m.isr &= ~I2CS_ISR_STOPF;
    if (v & I2CS_ICR_BERRCF) m.isr &= ~I2CS_ISR_BERR;
    if (v & I2CS_ICR_ARLOCF) m.isr &= ~I2CS_ISR_ARLO;
    if (v & I2CS_ICR_OVRCF) m.isr &= ~I2CS_ISR_OVR;
}
uint8_t i2cs_rxdr_read(void) { m.isr &= ~I2CS_ISR_RXNE; return m.rxdr; }
void i2cs_txdr_write(uint8_t v)
{
    if (m.txdr_full) {
        m.errors++;
        fprintf(stderr, "i2c model: TXDR written while full\n");
    }
    m.txdr = v;
    m.txdr_full = 1;
    m.isr &= ~I2CS_ISR_TXIS;
}

/* take the interrupt until nothing enabled is pending */
static void service(void)
{
    for (int i = 0; i < 16 && (m.isr & IRQ_FLAGS); i++) {
        m.calls++;
        host_i2c_isr();
    }
    if (m.isr & IRQ_FLAGS) {
        m.errors++;
        fprintf(stderr, "i2c model: handler left ISR = %#x\n", m.isr);
        m.isr &= ~IRQ_FLAGS;
    }
}

int i2cs_start(uint8_t addr7, int read)
{
    if (!m.enabled || addr7 != m.own)
        return 0;
    m.isr |= I2CS_ISR_ADDR | (read ? I2CS_ISR_DIR : 0);
    service();                                  /* SCL held while ADDR is set */
    m.active = 1;
    m.reading = read;
    if (read && !m.txdr_full) {
        m.isr |= I2CS_ISR_TXIS;
        service();
    }
    return 1;
}

int i2cs_write_byte(uint8_t b)
{
    if (m.isr & I2CS_ISR_RXNE)
        service();
    if (m.isr & I2CS_ISR_RXNE) {
        m.errors++;
        return 0;
    }
    m.rxdr = b;
    m.isr |= I2CS_ISR_RXNE;
    service();
    return 1;                                   /* SBC = 0: the hardware ACKs */
}

uint8_t i2cs_read_byte(int ack)
{
    if (!m.txdr_full) {
        m.isr |= I2CS_ISR_TXIS;
        service();
    }
    if (!m.txdr_full) {
        m.errors++;
        fprintf(stderr, "i2c model: no byte to send\n");
        return 0xFF;
    }
    uint8_t v = m.txdr;
    m.txdr_full = 0;
    m.isr |= I2CS_ISR_TXIS;                     /* TXDR empty again: ask for the next byte during this one */
    service();
    if (!ack) {
        m.isr |= I2CS_ISR_NACKF;
        service();
    }
    return v;
}

void i2cs_stop(void)
{
    if (!m.active)
        return;
    m.isr |= I2CS_ISR_STOPF;
    service();
    m.active = 0;
}
