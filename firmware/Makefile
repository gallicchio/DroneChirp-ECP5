# DroneChirp-ECP5 pMCU firmware (STM32G071CBU6), forked from DroneChirp-TXR's (CHANGES-ecp5.md).
#
#   make            firmware.elf / .bin / .hex in build/, and the size
#   make test       the host tests (gcc on this PC); DRONECHIRP_HEATER=1r2 make test: with the opt-in 1.2 ohm strings.
#                   It also runs the unit tests built for the one-converter netlist (BOARD_NETLIST=13, config.h)
#   make gen        regenerate src/gen/ and test/gen/ from the data-sheet transcriptions, the thermal model (or,
#                   until the board's thermal layout exists, the pod's gains) and the filter bank's table (gen/bank.py)
#   make check-gen  fail if the committed generated files are stale
#   make flash      program over SWD (ST-LINK + Tag-Connect TC2030) with openocd
#   make clean
#
# The ARM toolchain is named explicitly: the PATH may hold an older one (Xilinx's) first.

CROSS    ?= /usr/bin/arm-none-eabi-
CC        = $(CROSS)gcc
OBJCOPY   = $(CROSS)objcopy
SIZE      = $(CROSS)size
PYTHON   ?= python3
HOSTCC   ?= gcc
HOSTCXX  ?= g++

# DRONECHIRP_HEATER=1r2 (the name gen/ and sim/ use): the opt-in 1.2 ohm heater strings (config.h HEATER_STRING_1R2),
# built in build_1r2/ so the two never share objects; unset or 1r5: the default 1.5 ohm strings, in build/
ifeq ($(DRONECHIRP_HEATER),1r2)
EXTRA_CFLAGS += -DHEATER_STRING_1R2
BUILD    := build_1r2
else ifneq ($(filter-out 1r5,$(DRONECHIRP_HEATER)),)
$(error DRONECHIRP_HEATER=$(DRONECHIRP_HEATER): expected 1r5 or 1r2)
else
BUILD    := build
endif
# BOARD_NETLIST=13, 14 or 15: the build for a superseded netlist (config.h BOARD_NETLIST; unset or 16: rp16, the board
# to be made), in its own directory
ifneq ($(filter-out 16,$(BOARD_NETLIST)),)
ifeq ($(filter 13 14 15,$(BOARD_NETLIST)),)
$(error BOARD_NETLIST=$(BOARD_NETLIST): expected 16, 15, 14 or 13)
endif
EXTRA_CFLAGS += -DBOARD_NETLIST=$(BOARD_NETLIST)
BUILD    := $(BUILD)_rp$(BOARD_NETLIST)
endif
TARGET   := $(BUILD)/firmware

PORTABLE := src/app.c src/heater.c src/lmx2572.c src/pe43711.c src/regs.c src/host_i2c_isr.c \
            src/host_slave.c src/telemetry.c src/tmp117.c src/sensbus.c src/monitor.c src/sensors.c src/adc16.c
TGTSRC   := src/target/startup_stm32g071.c src/target/hw_stm32.c src/target/main.c
GEN      := src/gen/lmx2572_regs.h src/gen/heater_params.h

CFLAGS   := -mcpu=cortex-m0plus -mthumb -mfloat-abi=soft -Os -g3 -std=c11 -Wall -Wextra -Wshadow -Werror \
            -ffunction-sections -fdata-sections -fno-common \
            -DTARGET_STM32 -DSTM32G071xx $(EXTRA_CFLAGS) \
            -Isrc -Ivendor/cmsis-device-g0/Include -Ivendor/cmsis-core/Include
LDFLAGS  := -mcpu=cortex-m0plus -mthumb -T src/target/stm32g071cb.ld -nostartfiles -Wl,--gc-sections \
            -Wl,-Map=$(TARGET).map -Wl,--print-memory-usage --specs=nano.specs --specs=nosys.specs

OBJS     := $(patsubst src/%.c,$(BUILD)/obj/%.o,$(PORTABLE) $(TGTSRC))

.PHONY: all test gen check-gen flash clean
all: $(TARGET).elf $(TARGET).bin $(TARGET).hex
	@$(SIZE) $(TARGET).elf

$(BUILD)/obj/%.o: src/%.c $(GEN) $(wildcard src/*.h src/target/*.h) Makefile
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

$(TARGET).elf: $(OBJS) src/target/stm32g071cb.ld
	$(CC) $(LDFLAGS) $(OBJS) -o $@ -lgcc

$(TARGET).bin: $(TARGET).elf
	$(OBJCOPY) -O binary $< $@

$(TARGET).hex: $(TARGET).elf
	$(OBJCOPY) -O ihex $< $@

gen:
	$(PYTHON) tools/lmx2572_regs.py
	$(PYTHON) tools/heater_design.py
	$(PYTHON) tools/band_table.py

check-gen:
	$(PYTHON) tools/lmx2572_regs.py --check
	$(PYTHON) tools/heater_design.py --check
	$(PYTHON) tools/band_table.py --check

test:
	$(MAKE) -C test HOSTCC=$(HOSTCC) HOSTCXX=$(HOSTCXX) PYTHON=$(PYTHON)
ifeq ($(filter-out 16,$(BOARD_NETLIST)),)
	$(MAKE) -C test HOSTCC=$(HOSTCC) BOARD_NETLIST=13 unit
endif
	$(PYTHON) test/test_swd_regs.py
	$(PYTHON) test/test_pin_modes.py
	$(PYTHON) test/test_netlist.py

flash: $(TARGET).elf
	openocd -f interface/stlink.cfg -f target/stm32g0x.cfg -c "program $(TARGET).elf verify reset exit"

clean:
	rm -rf build build_1r2 build_rp13 build_1r2_rp13 build_rp14 build_1r2_rp14 build_rp15 build_1r2_rp15
	$(MAKE) -C test clean
