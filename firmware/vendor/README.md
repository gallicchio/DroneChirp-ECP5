# Vendored headers

| Directory | What | From | Version | Licence |
|---|---|---|---|---|
| `cmsis-device-g0/Include/` | `stm32g0xx.h`, `stm32g071xx.h`, `system_stm32g0xx.h` (register definitions) | <https://github.com/STMicroelectronics/cmsis-device-g0> | commit 7c77b7cbcee497dfbb5cc08f9562a80515e78013 (2026-10-09) | Apache-2.0 (`cmsis-device-g0/LICENSE.md`) |
| `cmsis-core/Include/` | `core_cm0plus.h`, `cmsis_compiler.h`, `cmsis_gcc.h`, `cmsis_version.h`, `mpu_armv7.h` | <https://github.com/ARM-software/CMSIS_5>, `CMSIS/Core/Include` | tag 5.9.0 | Apache-2.0 (`cmsis-core/LICENSE.txt`) |

Only the headers the firmware includes were copied, unmodified. ST's `system_stm32g0xx.c` and startup files were not
used: `src/target/` has this project's own startup, clock set-up and linker script.
