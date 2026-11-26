/* i2c_slave_hw.h - the five register accesses host_i2c_isr() makes to the STM32G0's I2C1 (RM0444 I2C_ISR, I2C_ICR,
 * I2C_RXDR, I2C_TXDR).  On the target they are the registers; on the PC, test/i2c_slave_model.c implements them
 * with a model of the peripheral's slave behaviour, so the same handler runs in both. */
#ifndef I2C_SLAVE_HW_H
#define I2C_SLAVE_HW_H
#include <stdint.h>

/* I2C_ISR bits (RM0444 32.7.7); hw_stm32.c checks them against ST's header */
#define I2CS_ISR_TXE    (1u << 0)
#define I2CS_ISR_TXIS   (1u << 1)
#define I2CS_ISR_RXNE   (1u << 2)
#define I2CS_ISR_ADDR   (1u << 3)
#define I2CS_ISR_NACKF  (1u << 4)
#define I2CS_ISR_STOPF  (1u << 5)
#define I2CS_ISR_BERR   (1u << 8)
#define I2CS_ISR_ARLO   (1u << 9)
#define I2CS_ISR_OVR    (1u << 10)
#define I2CS_ISR_DIR    (1u << 16)
/* I2C_ICR bits (RM0444 32.7.8) */
#define I2CS_ICR_ADDRCF (1u << 3)
#define I2CS_ICR_NACKCF (1u << 4)
#define I2CS_ICR_STOPCF (1u << 5)
#define I2CS_ICR_BERRCF (1u << 8)
#define I2CS_ICR_ARLOCF (1u << 9)
#define I2CS_ICR_OVRCF  (1u << 10)

#ifdef TARGET_STM32
#include "stm32g0xx.h"
static inline uint32_t i2cs_isr_read(void) { return I2C1->ISR; }
static inline void i2cs_isr_flush_tx(void) { I2C1->ISR = I2CS_ISR_TXE; }      /* writing TXE = 1 flushes TXDR */
static inline void i2cs_icr_write(uint32_t v) { I2C1->ICR = v; }
static inline uint8_t i2cs_rxdr_read(void) { return (uint8_t)I2C1->RXDR; }
static inline void i2cs_txdr_write(uint8_t v) { I2C1->TXDR = v; }
#else
uint32_t i2cs_isr_read(void);
void i2cs_isr_flush_tx(void);
void i2cs_icr_write(uint32_t v);
uint8_t i2cs_rxdr_read(void);
void i2cs_txdr_write(uint8_t v);
#endif

void host_i2c_isr(void);

#endif
