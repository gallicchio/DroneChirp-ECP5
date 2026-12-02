/* board.h - the thin hardware layer.  src/target/hw_stm32.c implements it on the STM32G071; test/sim.c implements it
 * on the PC with models of the board's chips.  Everything above this layer is portable C. */
#ifndef BOARD_H
#define BOARD_H

#include <stdint.h>
#include "config.h"

/* push-pull outputs.  (ALERT_N, PA6's open-drain output to an FPGA ball, is gone since 2026-11-27: the FPGA polls
 * STATUS and ALERT_LATCH over I2C, and PA6 is ADC IN6, ADC_FTUNE) */
typedef enum {
    PIN_FF_EN_A, PIN_FF_EN_B, PIN_PLL_CE, PIN_PLL_SYNC, PIN_PLL_SYSREFREQ, PIN_PLL_CSB,
    PIN_ATTA_LE, PIN_ATTB_LE, PIN_LED_LOCK, PIN_LED_HEAT,
    PIN_REF_FILTA,                  /* the LTC6957-1's FILTA (10 k pull-up); FILTB is strapped high on the board */
    /* each channel's first PE42540's V1 / V2 (the second takes V1 inverted, by a 74LVC2G14 gate, and V2 itself).
     * 100 k pulls hold the lines until the pMCU drives them: channel A's up (H H, row C), channel B's down (L L,
     * row D).  PC15 was LED_TX, PC7 was REF_FILTB. */
    PIN_BAND_A_V1, PIN_BAND_A_V2,   /* PB12, PC15 */
    PIN_BAND_B_V1, PIN_BAND_B_V2,   /* PB10, PC7 */
#ifdef HEAT_ARM_PIN
    PIN_HEAT_ARM,                   /* PA1 (rp14): high lets THERM_N rise and so the heaters run (config.h) */
#endif
#ifdef WDT_EN_PIN
    PIN_WDT_EN,                     /* PA0 (rp15): high lets the MAX6369 run once the FPGA is configured (config.h) */
#endif
    PIN_COUNT
} out_pin_t;
/* the two LEDs: the pin level that lights one (rp14: the pins sink) */
#ifdef LED_ACTIVE_LOW
#define LED_LEVEL(on) ((on) ? 0 : 1)
#else
#define LED_LEVEL(on) ((on) ? 1 : 0)
#endif

#define REFBUF_HIZ (-1)             /* IN_SEL as an analog input: the LMK1D1204's outputs are static */

void     hw_init(void);
uint32_t hw_millis(void);
void     hw_delay_us(uint32_t us);  /* busy-wait at least `us` (interrupts may lengthen it); for waits under 1 ms */
void     hw_watchdog_kick(void);
uint32_t hw_irq_save(void);
void     hw_irq_restore(uint32_t state);

void     hw_pin_write(out_pin_t pin, int level);
void     hw_refbuf_sel(int mode);   /* REFBUF_HIZ, 0 or 1 */
int      hw_pll_muxout(void);       /* PD3: the LMX2572's lock detect */
int      hw_tx_en(void);            /* PA12: TX_EN, the FPGA's ball directly (10 k down; no translator on this board) */
int      hw_therm_n(void);          /* PB11: the TMP117s' ALERT pins wire-ORed, active low; gates the heater PWMs */

/* SPI2: mode 0, MSB first, 8-bit frames.  hw_spi_enable(0) parks SCK/MOSI low and CSB as an input (the LMX2572's
 * 10 k pull-up), so nothing drives the PLL's logic pins before its rail is up. */
void     hw_spi_enable(int on);
void     hw_spi_write(const uint8_t *buf, unsigned n);   /* blocking, ~1 us a byte */

/* ADC: one scan of ADC_NCH channels, 16x oversampled to 16 bits.  Returns 1 and fills `codes` when a new scan is
 * ready (and starts the next one), else 0. */
int      hw_adc_poll(uint16_t codes[ADC_NCH]);
uint16_t hw_vrefint_cal(void);      /* 12-bit VREFINT reading at VDDA = 3.0 V, from the factory */

void     hw_heater_pwm(int group, uint16_t duty);         /* 0..HEATER_PWM_TOP */

/* I2C2 master (the TMP117s): non-blocking.  start() returns 0 if accepted; poll() returns I2CM_*. */
enum { I2CM_IDLE, I2CM_BUSY, I2CM_DONE, I2CM_ERR };
int      hw_i2c2_start(uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn);
int      hw_i2c2_poll(void);

/* I2C1 slave on the FPGA's bus (PB6/PB7): enable at a 7-bit address (HOST_I2C_ADDR); its interrupt calls
 * host_i2c_isr(). */
void     hw_host_slave_enable(uint8_t addr7);

uint32_t hw_pps_count(void);        /* PA15 (TIM2 CH1): PPS_GPSDO's rising edges (the same line is an FPGA ball) */
void     hw_uid(uint32_t uid[3]);
uint8_t  hw_reset_cause(void);      /* RESET_CAUSE_* below */
enum { RESET_CAUSE_POWER = 1, RESET_CAUSE_PIN = 2, RESET_CAUSE_WATCHDOG = 4, RESET_CAUSE_SOFTWARE = 8,
       RESET_CAUSE_OTHER = 16, RESET_CAUSE_OPTION = 32 };   /* _OPTION: the option-byte loader's (hw_boot_opt_clear_sel) */

/* the option bytes' boot bits as the last reset loaded them, the BOOT0 pin (PA14) as it reads now, and whether this
 * power-up has already tried to program them (RM0444 2.5, 3.4.2; config.h "the boot strap") */
#define HW_OPT_NBOOT_SEL (1u << 0)
#define HW_OPT_NBOOT1    (1u << 1)
#define HW_OPT_NBOOT0    (1u << 2)
#define HW_OPT_BOOT0_PIN (1u << 3)
#define HW_OPT_VERR      (1u << 8)
#define HW_OPT_TRIED     (1u << 9)
uint32_t hw_boot_opt(void);
/* program nBOOT_SEL = 0, every other option as loaded, and reset through the option-byte loader.  Blocks about 30 ms
 * with interrupts off.  On the chip it returns only if the programming failed (-1); on the PC model it returns 0 and the
 * reset follows at the end of the pass, so the caller returns at once */
int      hw_boot_opt_clear_sel(void);

/* per-board calibration in the last flash page.  save() blocks for the erase (~22 ms), which stretches SCL on
 * the host's I2C while it runs.  Both return 0 on success. */
int      hw_cal_load(uint8_t *buf, unsigned n);
int      hw_cal_save(const uint8_t *buf, unsigned n);

/* reset into the STM32's system-memory bootloader (I2C, USART, SPI; AN2606) */
void     hw_enter_bootloader(void);

#endif
