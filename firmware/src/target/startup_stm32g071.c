/* startup_stm32g071.c - vector table and reset handler for the STM32G071 (RM0444 table "Vector table"). */
#include <stdint.h>
#include "stm32g0xx.h"

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;
extern int main(void);

/* set by hw_enter_bootloader() before a software reset; .noinit is not cleared by the startup code */
__attribute__((section(".noinit"))) volatile uint32_t boot_request;
#define BOOT_REQUEST_MAGIC 0xB0071D7Au
#define SYSMEM_BASE 0x1FFF0000u        /* system memory (bootloader), RM0444 memory map */

void Reset_Handler(void);
void Default_Handler(void);
void SysTick_Handler(void) __attribute__((weak, alias("Default_Handler")));
void I2C1_IRQHandler(void) __attribute__((weak, alias("Default_Handler")));
void TIM2_IRQHandler(void) __attribute__((weak, alias("Default_Handler")));
void HardFault_Handler(void) __attribute__((weak, alias("Default_Handler")));

__attribute__((section(".isr_vector"), used)) static void (*const vectors[16 + 32])(void) = {
    (void (*)(void))(&_estack),
    Reset_Handler,
    Default_Handler,        /* NMI */
    HardFault_Handler,
    0, 0, 0, 0, 0, 0, 0,
    Default_Handler,        /* SVCall */
    0, 0,
    Default_Handler,        /* PendSV */
    SysTick_Handler,
    /* IRQ 0..31 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,     /* WWDG PVD RTC_TAMP FLASH */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,     /* RCC EXTI0_1 EXTI2_3 EXTI4_15 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,     /* UCPD DMA1_Ch1 DMA1_Ch2_3 DMA1_Ch4_7 */
    Default_Handler, Default_Handler, Default_Handler, TIM2_IRQHandler,     /* ADC_COMP TIM1_BRK TIM1_CC TIM2 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,     /* TIM3 TIM6 TIM7 TIM14 */
    Default_Handler, Default_Handler, Default_Handler, I2C1_IRQHandler,     /* TIM15 TIM16 TIM17 I2C1 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,     /* I2C2 SPI1 SPI2 USART1 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,     /* USART2 USART3_4 CEC (reserved) */
};

static void jump_to_bootloader(void)
{
    /* map system memory at 0 and start the bootloader with its own stack pointer and reset vector */
    RCC->APBENR2 |= RCC_APBENR2_SYSCFGEN;
    SYSCFG->CFGR1 = (SYSCFG->CFGR1 & ~SYSCFG_CFGR1_MEM_MODE) | SYSCFG_CFGR1_MEM_MODE_0;
    uint32_t sp = *(volatile uint32_t *)SYSMEM_BASE;
    uint32_t pc = *(volatile uint32_t *)(SYSMEM_BASE + 4);
    SCB->VTOR = SYSMEM_BASE;
    __set_MSP(sp);
    ((void (*)(void))pc)();
    for (;;) { }
}

void Reset_Handler(void)
{
    if (boot_request == BOOT_REQUEST_MAGIC) {      /* straight after a software reset: no peripheral is set up */
        boot_request = 0;
        jump_to_bootloader();
    }
    uint32_t *src = &_sidata, *dst = &_sdata;
    while (dst < &_edata)
        *dst++ = *src++;
    for (dst = &_sbss; dst < &_ebss; )
        *dst++ = 0;
    main();
    for (;;) { }
}

void Default_Handler(void)
{
    /* an unexpected interrupt or a fault: stop here; the watchdog resets the chip (and with it every output to its
     * pulled default: muted, PLL off, REFCLK off, heaters off) */
    for (;;) { }
}
