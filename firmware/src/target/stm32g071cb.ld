/* stm32g071cb.ld - STM32G071CBU6: 128 KB flash (64 pages of 2 KB), 36 KB SRAM (RM0444, DS12232).
 * The last flash page holds the per-board calibration (CAL, see src/regs.h), outside the program. */
ENTRY(Reset_Handler)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 126K
    CALPAGE (r) : ORIGIN = 0x0801F800, LENGTH = 2K
    RAM (rwx)   : ORIGIN = 0x20000000, LENGTH = 36K
}

_estack = ORIGIN(RAM) + LENGTH(RAM);
_cal_page = ORIGIN(CALPAGE);
_min_stack = 0x800;

SECTIONS
{
    .isr_vector : {
        . = ALIGN(4);
        KEEP(*(.isr_vector))
        . = ALIGN(4);
    } > FLASH

    .text : {
        . = ALIGN(4);
        *(.text*)
        *(.rodata*)
        *(.glue_7) *(.glue_7t)
        KEEP(*(.init)) KEEP(*(.fini))
        . = ALIGN(4);
        _etext = .;
    } > FLASH

    .ARM.exidx : { *(.ARM.exidx* .gnu.linkonce.armexidx.*) } > FLASH

    _sidata = LOADADDR(.data);
    .data : {
        . = ALIGN(4);
        _sdata = .;
        *(.data*)
        . = ALIGN(4);
        _edata = .;
    } > RAM AT > FLASH

    .bss (NOLOAD) : {
        . = ALIGN(4);
        _sbss = .;
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    /* survives a software reset: the request to start the system bootloader */
    .noinit (NOLOAD) : {
        . = ALIGN(4);
        *(.noinit*)
        . = ALIGN(4);
    } > RAM

    ASSERT(. + _min_stack <= _estack, "not enough RAM left for the stack")

    /DISCARD/ : { *(.ARM.attributes) }
}
