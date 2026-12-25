/* hw_stm32.c - board.h on the STM32G071CBU6 (registers per RM0444; pins per docs/INTERFACES_POD.md 3.3 as changed by
 * docs/INTERFACES.md 3: the netlist's U407).
 *
 * Clock: the reset clock, HSI16, for everything (SYSCLK = HCLK = PCLK = 16 MHz, flash 0 wait states).  Nothing
 * here needs more, and fewer clocks means fewer ways to fail.  The I2C1 slave interrupt has the highest priority. */
#include <string.h>
#include "stm32g0xx.h"
#include "board.h"
#include "i2c_clear.h"
#include "i2c_slave_hw.h"

/* the handler's bit definitions must be ST's */
_Static_assert(I2CS_ISR_TXE == I2C_ISR_TXE && I2CS_ISR_TXIS == I2C_ISR_TXIS && I2CS_ISR_RXNE == I2C_ISR_RXNE &&
               I2CS_ISR_ADDR == I2C_ISR_ADDR && I2CS_ISR_NACKF == I2C_ISR_NACKF && I2CS_ISR_STOPF == I2C_ISR_STOPF &&
               I2CS_ISR_BERR == I2C_ISR_BERR && I2CS_ISR_ARLO == I2C_ISR_ARLO && I2CS_ISR_OVR == I2C_ISR_OVR &&
               I2CS_ISR_DIR == I2C_ISR_DIR, "I2C_ISR bits");
_Static_assert(I2CS_ICR_ADDRCF == I2C_ICR_ADDRCF && I2CS_ICR_NACKCF == I2C_ICR_NACKCF &&
               I2CS_ICR_STOPCF == I2C_ICR_STOPCF && I2CS_ICR_BERRCF == I2C_ICR_BERRCF &&
               I2CS_ICR_ARLOCF == I2C_ICR_ARLOCF && I2CS_ICR_OVRCF == I2C_ICR_OVRCF, "I2C_ICR bits");

#define VREFINT_CAL_ADDR ((const volatile uint16_t *)0x1FFF75AAu)   /* DS12232 "Internal voltage reference" */
#define DMAMUX_REQ_ADC 5u                                            /* RM0444 DMAMUX table: ADC */
#define I2C_TIMING_100K 0x30420F13u     /* RM0444 timing example, I2CCLK 16 MHz, standard mode */
#define I2C_TIMING_400K 0x10320309u     /* ... fast mode: the slave's SDADEL/SCLDEL suit 100 and 400 kHz masters */
#define CAL_PAGE 63u
#define CAL_ADDR (0x08000000u + CAL_PAGE * 2048u)

/* ---- pins ------------------------------------------------------------------------------------------------------ */
typedef struct { GPIO_TypeDef *port; uint8_t pin; } pin_t;

/* The host's I2C (PMCU_SCL/PMCU_SDA, the FPGA's) is on PB6/PB7 (pins 45/46: the netlist's U407), the pins the system
 * bootloader's I2C1 uses (DS12232 3.5), so the FPGA can reach the bootloader; PLL_SYSREFREQ is on PB8 (47) and
 * REFBUF_SEL on PB9 (48), as on the pod. */
#define HOST_SCL  { GPIOB, 6 }
#define HOST_SDA  { GPIOB, 7 }
#define SYSREFREQ { GPIOB, 8 }
#define REFBUF    { GPIOB, 9 }

static const pin_t out_pins[PIN_COUNT] = {
    [PIN_FF_EN_A] = { GPIOF, 0 },  [PIN_FF_EN_B] = { GPIOF, 1 },  [PIN_PLL_CE] = { GPIOB, 4 },
    [PIN_PLL_SYNC] = { GPIOB, 5 }, [PIN_PLL_SYSREFREQ] = SYSREFREQ, [PIN_PLL_CSB] = { GPIOD, 0 },
    [PIN_ATTA_LE] = { GPIOD, 2 },  [PIN_ATTB_LE] = { GPIOB, 3 },  [PIN_LED_LOCK] = { GPIOC, 13 },
    [PIN_LED_HEAT] = { GPIOC, 14 }, [PIN_REF_FILTA] = { GPIOC, 6 },
    /* the band selects: pins 24, 3, 22, 31.  PC15 was LED_TX (the TX LED shows TX_EN itself), PC7 was
     * REF_FILTB (strapped high now), PB10 was ADC_IN11 (no longer scanned) */
    [PIN_BAND_A_V1] = { GPIOB, 12 }, [PIN_BAND_A_V2] = { GPIOC, 15 },
    [PIN_BAND_B_V1] = { GPIOB, 10 }, [PIN_BAND_B_V2] = { GPIOC, 7 },
#ifdef HEAT_ARM_PIN
    [PIN_HEAT_ARM] = { GPIOA, 1 },                 /* pin 12 (rp14); the pod's VIO_MON, then MON_CC2, then unconnected */
#endif
#ifdef WDT_EN_PIN
    [PIN_WDT_EN] = { GPIOA, 0 },                   /* pin 11 (rp15); the pod's R_GA, then MON_CC1, then unconnected */
#endif
};
static const pin_t pin_scl = HOST_SCL, pin_sda = HOST_SDA, pin_refbuf = REFBUF;

enum { MODE_IN = 0, MODE_OUT = 1, MODE_AF = 2, MODE_AN = 3 };

static void pin_mode(GPIO_TypeDef *p, unsigned n, unsigned mode)
{
    p->MODER = (p->MODER & ~(3u << (2 * n))) | (mode << (2 * n));
}

static void pin_af(GPIO_TypeDef *p, unsigned n, unsigned af)
{
    volatile uint32_t *r = &p->AFR[n >> 3];
    *r = (*r & ~(0xFu << (4 * (n & 7)))) | (af << (4 * (n & 7)));
    pin_mode(p, n, MODE_AF);
}

static void pin_od(GPIO_TypeDef *p, unsigned n) { p->OTYPER |= 1u << n; }
static void pin_pd(GPIO_TypeDef *p, unsigned n) { p->PUPDR = (p->PUPDR & ~(3u << (2 * n))) | (2u << (2 * n)); }
static void pin_speed(GPIO_TypeDef *p, unsigned n, unsigned s) { p->OSPEEDR = (p->OSPEEDR & ~(3u << (2 * n))) | (s << (2 * n)); }
static void pin_set(GPIO_TypeDef *p, unsigned n, int level) { p->BSRR = level ? (1u << n) : (1u << (n + 16)); }

void hw_pin_write(out_pin_t pin, int level) { pin_set(out_pins[pin].port, out_pins[pin].pin, level); }

void hw_refbuf_sel(int mode)
{
    if (mode == REFBUF_HIZ) {
        pin_mode(pin_refbuf.port, pin_refbuf.pin, MODE_AN);   /* no input buffer, no pull: the LMK1D1204 sees open */
    } else {
        pin_set(pin_refbuf.port, pin_refbuf.pin, mode);
        pin_mode(pin_refbuf.port, pin_refbuf.pin, MODE_OUT);
    }
}

int hw_pll_muxout(void) { return (GPIOD->IDR >> 3) & 1; }
int hw_tx_en(void) { return (GPIOA->IDR >> 12) & 1; }
int hw_therm_n(void) { return (GPIOB->IDR >> 11) & 1; }

/* ---- time, interrupts, watchdog -------------------------------------------------------------------------------- */
static volatile uint32_t ms;
void SysTick_Handler(void) { ms++; }
uint32_t hw_millis(void) { return ms; }

/* SysTick counts HCLK (16 MHz) down from LOAD = 15999 and reloads at 0: 16 counts a microsecond.  Summing the
 * counts that pass keeps the wait right across reloads; an interrupt meanwhile only lengthens it. */
void hw_delay_us(uint32_t us)
{
    const uint32_t period = SysTick->LOAD + 1u;
    uint32_t need = us * 16u, done = 0, last = SysTick->VAL;
    while (done < need) {
        uint32_t now = SysTick->VAL;
        done += (last >= now) ? last - now : last + period - now;
        last = now;
    }
}

uint32_t hw_irq_save(void) { uint32_t p = __get_PRIMASK(); __disable_irq(); return p; }
void hw_irq_restore(uint32_t s) { if (!s) __enable_irq(); }

void hw_watchdog_kick(void) { IWDG->KR = 0xAAAAu; }

static void watchdog_start(void)
{
    RCC->APBENR1 |= RCC_APBENR1_DBGEN;
    DBG->APBFZ1 |= DBG_APB_FZ1_DBG_IWDG_STOP;      /* stop it while a debugger halts the core */
    IWDG->KR = 0xCCCCu;                            /* start (also starts the LSI) */
    IWDG->KR = 0x5555u;                            /* unlock PR/RLR */
    IWDG->PR = 3;                                  /* LSI 32 kHz / 32 = 1 kHz */
    IWDG->RLR = WATCHDOG_MS;
    for (int i = 0; i < 100000 && IWDG->SR; i++) { }
    IWDG->KR = 0xAAAAu;
}

/* ---- SPI2 ------------------------------------------------------------------------------------------------------ */
void hw_spi_enable(int on)
{
    if (on) {
        pin_mode(GPIOD, 0, MODE_OUT);              /* CSB: the level hw_pin_write() left (high) */
        pin_af(GPIOD, 1, 1);                       /* SPI2_SCK AF1 */
        pin_af(GPIOB, 15, 0);                      /* SPI2_MOSI AF0 */
        SPI2->CR1 |= SPI_CR1_SPE;
    } else {
        SPI2->CR1 &= ~SPI_CR1_SPE;
        pin_set(GPIOD, 1, 0);
        pin_set(GPIOB, 15, 0);
        pin_mode(GPIOD, 1, MODE_OUT);
        pin_mode(GPIOB, 15, MODE_OUT);
        pin_mode(GPIOD, 0, MODE_AN);               /* CSB released to its pull-up */
    }
}

void hw_spi_write(const uint8_t *buf, unsigned n)
{
    for (unsigned i = 0; i < n; i++) {
        for (int t = 0; t < 1000 && !(SPI2->SR & SPI_SR_TXE); t++) { }
        *(volatile uint8_t *)&SPI2->DR = buf[i];
    }
    for (int t = 0; t < 1000 && (SPI2->SR & (SPI_SR_FTLVL | SPI_SR_BSY)); t++) { }
    while (SPI2->SR & SPI_SR_RXNE)
        (void)*(volatile uint8_t *)&SPI2->DR;      /* transmit-only: drop what came back on MISO */
    (void)SPI2->SR;
}

/* ---- ADC + DMA ------------------------------------------------------------------------------------------------- */
static volatile uint16_t adc_buf[ADC_NCH];

static void adc_start_scan(void)
{
    DMA1_Channel1->CCR = 0;
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)adc_buf;
    DMA1_Channel1->CNDTR = ADC_NCH;
    DMA1_Channel1->CCR = DMA_CCR_MINC | DMA_CCR_PSIZE_0 | DMA_CCR_MSIZE_0 | DMA_CCR_EN;
    /* DMA in one-shot mode: the ADC stops asking after the DMA's last transfer, "even if a conversion has been started
     * again".  Whether a new CNDTR alone wakes it is not said, so the request is switched off and on (allowed while
     * ADSTART is 0, and the scan is over here) */
    ADC1->CFGR1 &= ~ADC_CFGR1_DMAEN;
    ADC1->CFGR1 |= ADC_CFGR1_DMAEN;
    ADC1->CR |= ADC_CR_ADSTART;
}

static void adc_init(void)
{
    RCC->APBENR2 |= RCC_APBENR2_ADCEN;
    RCC->AHBENR |= RCC_AHBENR_DMA1EN;
    ADC1->CR = ADC_CR_ADVREGEN;
    for (volatile int i = 0; i < 400; i++) { }     /* tADCVREG_STUP 20 us */
    ADC1->CFGR2 = ADC_CFGR2_CKMODE_0               /* PCLK / 2 = 8 MHz */
                | ADC_CFGR2_OVSE | (3u << ADC_CFGR2_OVSR_Pos);   /* 16 x, no shift: 16-bit result */
    ADC1->CR |= ADC_CR_ADCAL;
    for (int t = 0; t < 100000 && (ADC1->CR & ADC_CR_ADCAL); t++) { }
    ADC1->CFGR1 = ADC_CFGR1_DMAEN;                 /* 12-bit, right-aligned, one scan per ADSTART, DMA one-shot */
    ADC1->SMPR = 7u << ADC_SMPR_SMP1_Pos;          /* 160.5 cycles (20 us) on every channel: the dividers' sources, and
                                                    * ADC_FTUNE (IN6) through 10 k from a node held by 100 nF: DS12232
                                                    * Table 59 allows 50 k at 160.5 cycles of 35 MHz (4.6 us), and 20 us
                                                    * is 400 x 10 k x CADC (5 pF); 10 k x 100 nA of leakage is 1 mV, and
                                                    * the 16 x oversampled scan's charge kicks move the 100 nF node by
                                                    * well under 1 mV.  VREFINT needs 4 us */
    ADC1_COMMON->CCR |= ADC_CCR_VREFEN;
    ADC1->CHSELR = 0x27FCu;                        /* IN2-IN10 and IN13 (VREFINT), in that order (config.h ADC_*): IN5
                                                    * HEAT4_I, IN6 ADC_FTUNE (PA6, was ALERT_N); IN0/IN1 (PA0/PA1, were
                                                    * MON_CC1/MON_CC2, unconnected since 2026-11-27) are not scanned and
                                                    * stay in analog mode; IN11 (PB10) is BAND_B_V1, a GPIO */
    for (int t = 0; t < 100000 && !(ADC1->ISR & ADC_ISR_CCRDY); t++) { }
    ADC1->ISR = ADC_ISR_CCRDY | ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    for (int t = 0; t < 100000 && !(ADC1->ISR & ADC_ISR_ADRDY); t++) { }
    DMAMUX1_Channel0->CCR = DMAMUX_REQ_ADC;        /* DMA1 channel 1 <- ADC */
    adc_start_scan();
}

int hw_adc_poll(uint16_t codes[ADC_NCH])
{
    if (!(DMA1->ISR & DMA_ISR_TCIF1))
        return 0;
    DMA1->IFCR = DMA_IFCR_CGIF1;
    for (int i = 0; i < ADC_NCH; i++)
        codes[i] = adc_buf[i];
    adc_start_scan();
    return 1;
}

uint16_t hw_vrefint_cal(void) { return *VREFINT_CAL_ADDR; }

/* ---- TIM1 PWM (heaters): CH1-CH4 on PA8-PA11 (AF2), HEAT1-4_SET ------------------------------------------------- */
static void pwm_init(void)
{
    RCC->APBENR2 |= RCC_APBENR2_TIM1EN;
    TIM1->PSC = 0;
    TIM1->ARR = HEATER_PWM_TOP;
    TIM1->CCR1 = TIM1->CCR2 = TIM1->CCR3 = TIM1->CCR4 = 0;
    TIM1->CCMR1 = (6u << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE | (6u << TIM_CCMR1_OC2M_Pos) | TIM_CCMR1_OC2PE;
    TIM1->CCMR2 = (6u << TIM_CCMR2_OC3M_Pos) | TIM_CCMR2_OC3PE | (6u << TIM_CCMR2_OC4M_Pos) | TIM_CCMR2_OC4PE;
    TIM1->CCER = TIM_CCER_CC1E | TIM_CCER_CC2E | TIM_CCER_CC3E | TIM_CCER_CC4E;
    TIM1->BDTR = TIM_BDTR_MOE;                     /* advanced timer: outputs need the main output enable */
    TIM1->EGR = TIM_EGR_UG;
    TIM1->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    pin_speed(GPIOA, 8, 1);                        /* into 74LVC1G08s: 10 ns/V at most (speed 0: up to 38) */
    pin_speed(GPIOA, 9, 1);
    pin_speed(GPIOA, 10, 1);
    pin_speed(GPIOA, 11, 1);
    pin_af(GPIOA, 8, 2);
    pin_af(GPIOA, 9, 2);
    pin_af(GPIOA, 10, 2);
    pin_af(GPIOA, 11, 2);                          /* TIM1_CH4: PA11 AF2 (docs/research/PIN_TABLES.md, pin 33) */
}

void hw_heater_pwm(int group, uint16_t duty)
{
    if (duty > HEATER_PWM_TOP)
        duty = HEATER_PWM_TOP;
    if (group == 0) TIM1->CCR1 = duty;
    else if (group == 1) TIM1->CCR2 = duty;
    else if (group == 2) TIM1->CCR3 = duty;
    else if (group == 3) TIM1->CCR4 = duty;
}

/* ---- TIM2 input capture (PPS) ---------------------------------------------------------------------------------- */
static volatile uint32_t pps_count, pps_last;

void TIM2_IRQHandler(void)
{
    if (TIM2->SR & TIM_SR_CC1IF) {
        pps_last = TIM2->CCR1;                     /* reading CCR1 clears CC1IF */
        pps_count++;
    }
    TIM2->SR = 0;
}

static void pps_init(void)
{
    RCC->APBENR1 |= RCC_APBENR1_TIM2EN;
    TIM2->PSC = 15;                                /* 1 MHz */
    TIM2->ARR = 0xFFFFFFFFu;
    TIM2->CCMR1 = (1u << TIM_CCMR1_CC1S_Pos) | (3u << TIM_CCMR1_IC1F_Pos);   /* TI1, filter fCK_INT N = 8 */
    TIM2->CCER = TIM_CCER_CC1E;                    /* rising edge */
    TIM2->DIER = TIM_DIER_CC1IE;
    TIM2->CR1 = TIM_CR1_CEN;
    pin_af(GPIOA, 15, 2);
    NVIC_SetPriority(TIM2_IRQn, 2);
    NVIC_EnableIRQ(TIM2_IRQn);
}

uint32_t hw_pps_count(void) { return pps_count; }

/* ---- I2C2 master (TMP117s) -------------------------------------------------------------------------------------- */
static struct { const uint8_t *w; uint8_t *r; uint8_t addr, wn, rn, wi, ri, state; } m2;

/* the bus by hand, for i2c_clear.h: PB13 SCL, PB14 SDA, open drain, pulled up to +3V3 on the board */
static void bus_scl(int level) { pin_set(GPIOB, 13, level); }
static void bus_sda(int level) { pin_set(GPIOB, 14, level); }
static int bus_sda_in(void) { return (GPIOB->IDR >> 14) & 1; }
static void bus_half_bit(void) { hw_delay_us(5); }
static const i2c_lines_t bus_lines = { bus_scl, bus_sda, bus_sda_in, bus_half_bit };

static void i2c2_reset(void)
{
    I2C2->CR1 &= ~I2C_CR1_PE;
    (void)I2C2->CR1; (void)I2C2->CR1; (void)I2C2->CR1;
    pin_set(GPIOB, 13, 1); pin_set(GPIOB, 14, 1);
    pin_od(GPIOB, 13); pin_od(GPIOB, 14);
    pin_mode(GPIOB, 13, MODE_OUT); pin_mode(GPIOB, 14, MODE_OUT);
    i2c_clear(&bus_lines);                          /* a part that was cut off in the middle of a read lets go of SDA */
    pin_af(GPIOB, 13, 6); pin_af(GPIOB, 14, 6);
    I2C2->CR1 |= I2C_CR1_PE;
}

static void i2c2_init(void)
{
    RCC->APBENR1 |= RCC_APBENR1_I2C2EN;
    I2C2->TIMINGR = I2C_TIMING_100K;
    i2c2_reset();
}

int hw_i2c2_start(uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn)
{
    if (I2C2->ISR & I2C_ISR_BUSY)
        i2c2_reset();
    I2C2->ICR = I2C_ICR_NACKCF | I2C_ICR_STOPCF | I2C_ICR_BERRCF | I2C_ICR_ARLOCF;
    I2C2->ISR = I2C_ISR_TXE;                       /* flush TXDR: after a NACK on a data byte the next one is still in it, and
                                                    * would go out as this transaction's first byte, the register's number */
    m2.w = w; m2.r = r; m2.addr = addr7; m2.wn = wn; m2.rn = rn; m2.wi = m2.ri = 0; m2.state = I2CM_BUSY;
    if (wn)
        I2C2->CR2 = ((uint32_t)addr7 << 1) | ((uint32_t)wn << I2C_CR2_NBYTES_Pos) | (rn ? 0 : I2C_CR2_AUTOEND) |
                    I2C_CR2_START;
    else
        I2C2->CR2 = ((uint32_t)addr7 << 1) | I2C_CR2_RD_WRN | ((uint32_t)rn << I2C_CR2_NBYTES_Pos) |
                    I2C_CR2_AUTOEND | I2C_CR2_START;
    return 0;
}

int hw_i2c2_poll(void)
{
    if (m2.state != I2CM_BUSY)
        return m2.state;
    for (int guard = 0; guard < 8; guard++) {
        uint32_t isr = I2C2->ISR;
        if (isr & (I2C_ISR_BERR | I2C_ISR_ARLO)) {
            I2C2->ICR = I2C_ICR_BERRCF | I2C_ICR_ARLOCF;
            i2c2_reset();
            return m2.state = I2CM_ERR;
        }
        if (isr & I2C_ISR_NACKF) {                 /* the hardware sends STOP after a NACK */
            I2C2->ICR = I2C_ICR_NACKCF;
            m2.wi = 0xFF;
        } else if (isr & I2C_ISR_TXIS) {
            I2C2->TXDR = m2.wi < m2.wn ? m2.w[m2.wi++] : 0;
        } else if (isr & I2C_ISR_TC) {             /* write phase done: repeated START for the read */
            I2C2->CR2 = ((uint32_t)m2.addr << 1) | I2C_CR2_RD_WRN | ((uint32_t)m2.rn << I2C_CR2_NBYTES_Pos) |
                        I2C_CR2_AUTOEND | I2C_CR2_START;
        } else if (isr & I2C_ISR_RXNE) {
            uint8_t b = (uint8_t)I2C2->RXDR;
            if (m2.ri < m2.rn)
                m2.r[m2.ri++] = b;
        } else if (isr & I2C_ISR_STOPF) {
            I2C2->ICR = I2C_ICR_STOPCF;
            return m2.state = (m2.wi == m2.wn && m2.ri == m2.rn) ? I2CM_DONE : I2CM_ERR;
        } else {
            break;
        }
    }
    return I2CM_BUSY;
}

/* ---- I2C1 slave (the FPGA's bus) --------------------------------------------------------------------------------- */
void I2C1_IRQHandler(void) { host_i2c_isr(); }

void hw_host_slave_enable(uint8_t addr7)
{
    RCC->APBENR1 |= RCC_APBENR1_I2C1EN;
    pin_od(pin_scl.port, pin_scl.pin); pin_od(pin_sda.port, pin_sda.pin);       /* 4.7 k pull-ups on the board */
    pin_af(pin_scl.port, pin_scl.pin, 6); pin_af(pin_sda.port, pin_sda.pin, 6);
    I2C1->CR1 = 0;
    I2C1->TIMINGR = I2C_TIMING_400K;
    I2C1->OAR1 = 0;
    I2C1->OAR1 = I2C_OAR1_OA1EN | ((uint32_t)addr7 << 1);
    NVIC_SetPriority(I2C1_IRQn, 0);
    NVIC_EnableIRQ(I2C1_IRQn);
    I2C1->CR1 = I2C_CR1_PE | I2C_CR1_ADDRIE | I2C_CR1_RXIE | I2C_CR1_TXIE | I2C_CR1_STOPIE | I2C_CR1_NACKIE |
                I2C_CR1_ERRIE;
}

/* ---- identity, reset cause, calibration flash, bootloader --------------------------------------------------- */
void hw_uid(uint32_t uid[3])
{
    const volatile uint32_t *p = (const volatile uint32_t *)UID_BASE;
    uid[0] = p[0]; uid[1] = p[1]; uid[2] = p[2];
}

static uint8_t reset_cause;
uint8_t hw_reset_cause(void) { return reset_cause; }

int hw_cal_load(uint8_t *buf, unsigned n)
{
    memcpy(buf, (const void *)CAL_ADDR, n);
    return 0;
}

static int flash_wait(void)
{
    for (uint32_t t = 0; t < 2000000u; t++)
        if (!(FLASH->SR & FLASH_SR_BSY1))
            return (FLASH->SR & (FLASH_SR_PROGERR | FLASH_SR_WRPERR | FLASH_SR_PGAERR | FLASH_SR_SIZERR |
                                 FLASH_SR_PGSERR | FLASH_SR_MISERR | FLASH_SR_FASTERR)) ? -1 : 0;
    return -1;
}

int hw_cal_save(const uint8_t *buf, unsigned n)
{
    int rc = 0;
    if (n > 2048 || (n & 7))
        return -1;
    hw_watchdog_kick();
    FLASH->KEYR = 0x45670123u;
    FLASH->KEYR = 0xCDEF89ABu;
    FLASH->SR = 0xFFFFu;                           /* clear old error flags */
    if (flash_wait() == 0) {
        FLASH->CR = FLASH_CR_PER | (CAL_PAGE << FLASH_CR_PNB_Pos);
        FLASH->CR |= FLASH_CR_STRT;
        rc = flash_wait();
        FLASH->CR = 0;
        for (unsigned i = 0; rc == 0 && i < n; i += 8) {
            uint32_t lo, hi;
            memcpy(&lo, buf + i, 4);
            memcpy(&hi, buf + i + 4, 4);
            FLASH->CR = FLASH_CR_PG;
            *(volatile uint32_t *)(CAL_ADDR + i) = lo;
            *(volatile uint32_t *)(CAL_ADDR + i + 4) = hi;
            rc = flash_wait();
            FLASH->CR = 0;
        }
    } else {
        rc = -1;
    }
    FLASH->CR = FLASH_CR_LOCK;
    hw_watchdog_kick();
    return rc;
}

extern volatile uint32_t boot_request;
void hw_enter_bootloader(void)
{
    boot_request = 0xB0071D7Au;                    /* startup_stm32g071.c jumps to system memory after the reset */
    NVIC_SystemReset();
}

/* ---- the option bytes' boot bits (RM0444 2.5 and 3.4.2; config.h "the boot strap") ------------------------------- */
/* set before an option-byte write and never cleared: .noinit keeps it through every reset but a power-on, so a
 * power-up tries once */
__attribute__((section(".noinit"))) static volatile uint32_t opt_tried;
#define OPT_TRIED_MAGIC 0x0B7B5E10u
static uint8_t optverr_at_boot;

uint32_t hw_boot_opt(void)
{
    uint32_t o = FLASH->OPTR, r = 0;
    if (o & FLASH_OPTR_nBOOT_SEL) r |= HW_OPT_NBOOT_SEL;
    if (o & FLASH_OPTR_nBOOT1) r |= HW_OPT_NBOOT1;
    if (o & FLASH_OPTR_nBOOT0) r |= HW_OPT_NBOOT0;
    if (GPIOA->IDR & (1u << 14)) r |= HW_OPT_BOOT0_PIN;     /* PA14 stays SWCLK (AF0, pulled down): IDR reads the pin */
    if (optverr_at_boot) r |= HW_OPT_VERR;
    if (opt_tried == OPT_TRIED_MAGIC) r |= HW_OPT_TRIED;
    return r;
}

int hw_boot_opt_clear_sel(void)
{
    /* FLASH_OPTR reads what the last reset loaded (3.4.2's Caution), which is the configuration in force: the new
     * value is that with one bit cleared.  OPTSTRT erases the option page and programs every option register, with
     * the complements, from the registers as they stand; only FLASH_OPTR is written here, so the rest go back
     * unchanged */
    uint32_t want = FLASH->OPTR & ~FLASH_OPTR_nBOOT_SEL;
    int rc;
    opt_tried = OPT_TRIED_MAGIC;
    __disable_irq();                               /* nothing else may run, or touch the flash, until it is over */
    hw_watchdog_kick();                            /* 500 ms from here; the erase and the programming take about 30 */
    FLASH->KEYR = 0x45670123u;
    FLASH->KEYR = 0xCDEF89ABu;
    FLASH->OPTKEYR = 0x08192A3Bu;
    FLASH->OPTKEYR = 0x4C5D6E7Fu;
    FLASH->SR = 0xFFFFu;                           /* clear old error flags */
    rc = (FLASH->CR & (FLASH_CR_LOCK | FLASH_CR_OPTLOCK)) ? -1 : flash_wait();
    if (rc == 0) {
        FLASH->OPTR = want;
        FLASH->CR |= FLASH_CR_OPTSTRT;
        rc = flash_wait();
        hw_watchdog_kick();
        if (rc == 0) {
            FLASH->CR |= FLASH_CR_OBL_LAUNCH;      /* the option-byte loader's reset: the new value is in force after it */
            for (;;) { }
        }
    }
    FLASH->CR = FLASH_CR_LOCK;                     /* (also sets OPTLOCK) */
    __enable_irq();
    return -1;
}

/* ---- init ------------------------------------------------------------------------------------------------------ */
void hw_init(void)
{
    /* FLASH_ACR.EMPTY (RM0444 3.7.1) is latched at the option-byte load and "not affected by a system reset": after the
     * ROM bootloader has programmed a blank chip it still reads 1, so every later reset (NRST from the host, the
     * watchdog) would start the ROM again until a power cycle.  This code runs from the main flash, which is therefore
     * programmed: clear it */
    if (FLASH->ACR & FLASH_ACR_PROGEMPTY)
        FLASH->ACR &= ~FLASH_ACR_PROGEMPTY;
    uint32_t csr = RCC->CSR;
    /* (the option-byte loader's reset also sets PINRSTF, the pin being driven during every reset: asked first) */
    reset_cause = (csr & RCC_CSR_IWDGRSTF) ? RESET_CAUSE_WATCHDOG : (csr & RCC_CSR_OBLRSTF) ? RESET_CAUSE_OPTION
                : (csr & RCC_CSR_SFTRSTF) ? RESET_CAUSE_SOFTWARE
                : (csr & RCC_CSR_PWRRSTF) ? RESET_CAUSE_POWER : (csr & RCC_CSR_PINRSTF) ? RESET_CAUSE_PIN
                : RESET_CAUSE_OTHER;
    RCC->CSR |= RCC_CSR_RMVF;
    optverr_at_boot = (FLASH->SR & FLASH_SR_OPTVERR) ? 1 : 0;

    RCC->IOPENR |= RCC_IOPENR_GPIOAEN | RCC_IOPENR_GPIOBEN | RCC_IOPENR_GPIOCEN | RCC_IOPENR_GPIODEN |
                   RCC_IOPENR_GPIOFEN;
    RCC->APBENR2 |= RCC_APBENR2_SYSCFGEN;
    RCC->APBENR1 |= RCC_APBENR1_SPI2EN;
    /* UCPD dead-battery pull-downs on PA8, PB15, PD0, PD2 (DS12232 Table 12 note 4): strobe them away */
    SYSCFG->CFGR1 |= SYSCFG_CFGR1_UCPD1_STROBE | SYSCFG_CFGR1_UCPD2_STROBE;

    /* outputs, all at their safe level before their mode is set: FF_EN_A/B low (muted), and each channel's band
     * lines where their 100 k pulls have held them since reset: channel A's (PB12, PC15) high, row C; channel B's
     * (PB10, PC7) low, row D (gen/bank.py PULL).  So nothing moves when the pins become outputs.  The PE42540s' VDD
     * is +3V3, this chip's own rail. */
    for (int i = 0; i < PIN_COUNT; i++) {
        const pin_t *p = &out_pins[i];
        int band_a = (i == PIN_BAND_A_V1 || i == PIN_BAND_A_V2), band_b = (i == PIN_BAND_B_V1 || i == PIN_BAND_B_V2);
        int band = band_a || band_b;
        int led = (i == PIN_LED_LOCK || i == PIN_LED_HEAT);
        /* REF_FILTA and channel A's band lines high like their pull-ups; channel B's band lines low like their
         * pull-downs; the LEDs off (rp14: a high pin); everything else low, HEAT_ARM (rp14) included: not armed */
        pin_set(p->port, p->pin, (i == PIN_REF_FILTA || band_a) ? 1 : led ? LED_LEVEL(0) : 0);
        if (i == PIN_PLL_CSB)
            continue;                              /* stays analog (released) until hw_spi_enable(1) */
        pin_mode(p->port, p->pin, MODE_OUT);
        /* speed 0 (2 MHz, edges up to 100 ns) for the static lines and PC13-15 (3 mA RTC-domain pins, 2 MHz maximum);
         * speed 1 (15-30 ns, DS12232 table 53) for the rest: the latches go to inputs that want fast edges */
        pin_speed(p->port, p->pin, (i == PIN_LED_LOCK || i == PIN_LED_HEAT || i == PIN_REF_FILTA || band) ? 0 : 1);
    }
    hw_refbuf_sel(REFBUF_HIZ);
    pin_mode(GPIOD, 3, MODE_IN);                   /* MUXout: pull-down so an unpowered PLL reads unlocked */
    pin_pd(GPIOD, 3);
    pin_mode(GPIOA, 12, MODE_IN);                  /* TX_EN, the FPGA's ball (10 k pull-down on the board) */
    pin_mode(GPIOB, 11, MODE_IN);                  /* THERM_N (10 k pull-up to +3V3 on the board) */
    /* the ADC's pins, and PA0/PA1 where they are unconnected (rp13; PA1 is HEAT_ARM from rp14 and PA0 WDT_EN from rp15,
     * outputs set above, which this must not undo), in analog mode (their reset state, set again here): PA6 is
     * ADC_FTUNE, through 10 k from the delay chip's FTUNE node, so it must never be driven */
#ifndef WDT_EN_PIN
    pin_mode(GPIOA, 0, MODE_AN);
#endif
#ifndef HEAT_ARM_PIN
    pin_mode(GPIOA, 1, MODE_AN);
#endif
    pin_mode(GPIOA, 6, MODE_AN);

    /* mode 0, MSB first, PCLK / 4 = 4 MHz: at OSPEEDR's reset value the clock's edges may take longer than half a period
     * of 8 MHz (found on the pod, 2026-12-24); speed 1 gives 15-30 ns */
    pin_speed(GPIOD, 1, 1);
    pin_speed(GPIOB, 15, 1);
    SPI2->CR1 = SPI_CR1_MSTR | SPI_CR1_SSM | SPI_CR1_SSI | (1u << SPI_CR1_BR_Pos);
    SPI2->CR2 = (7u << SPI_CR2_DS_Pos) | SPI_CR2_FRXTH;      /* 8-bit frames */
    hw_spi_enable(0);

    pwm_init();
    adc_init();
    pps_init();
    SysTick_Config(16000u);                        /* 1 ms */
    NVIC_SetPriority(SysTick_IRQn, 3);
    i2c2_init();                                   /* after SysTick: i2c_clear's waits are hw_delay_us */
    watchdog_start();
}
