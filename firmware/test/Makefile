# Host tests for the pMCU firmware.  `make` (or `make -C test` from firmware/) builds and runs all of them:
#   unit_tests     the firmware's portable sources + sim.c / i2c_slave_model.c (fake hardware with chip models)
#   lmx2572 words  test_lmx2572_words.py decodes the generated register words back into fields
#   bands          test/gen/band_table.h still matches gen/bank.py
# (The pod's smartvio harness, Opal Kelly's smartvio-brain.cpp against the simulated pod, went with the SYZYGY DNA.)
HOSTCC   ?= gcc
HOSTCXX  ?= g++
PYTHON   ?= python3
# DRONECHIRP_HEATER=1r2: the opt-in 1.2 ohm heater strings (config.h HEATER_STRING_1R2), in build_1r2/
ifeq ($(DRONECHIRP_HEATER),1r2)
B        := build_1r2
HEATDEF  := -DHEATER_STRING_1R2
else ifneq ($(filter-out 1r5,$(DRONECHIRP_HEATER)),)
$(error DRONECHIRP_HEATER=$(DRONECHIRP_HEATER): expected 1r5 or 1r2)
else
B        := build
HEATDEF  :=
endif
# BOARD_NETLIST=13, 14 or 15: the unit tests built for a superseded netlist (../src/config.h; unset or 16: rp16), in
# their own directory
ifneq ($(filter-out 16,$(BOARD_NETLIST)),)
ifeq ($(filter 13 14 15,$(BOARD_NETLIST)),)
$(error BOARD_NETLIST=$(BOARD_NETLIST): expected 16, 15, 14 or 13)
endif
B        := $(B)_rp$(BOARD_NETLIST)
HEATDEF  += -DBOARD_NETLIST=$(BOARD_NETLIST)
endif
FWSRC    := ../src/app.c ../src/heater.c ../src/lmx2572.c ../src/pe43711.c ../src/regs.c \
            ../src/host_i2c_isr.c ../src/host_slave.c ../src/telemetry.c ../src/tmp117.c \
            ../src/sensbus.c ../src/monitor.c ../src/sensors.c ../src/adc16.c
SIMSRC   := sim.c sim_sensors.c sim_adc16.c i2c_slave_model.c
TESTSRC  := test_main.c test_slave.c test_regs.c test_lmx2572.c test_pe43711.c test_tmp117.c test_app.c test_band.c \
            test_monitor.c test_power.c test_sensors.c test_heater.c test_adc16.c test_boot.c
CFLAGS   := -std=c11 -O2 -g -Wall -Wextra -Wshadow -Werror -Wno-unused-function -I. -I../src -DHOST_TEST \
            -fsanitize=address,undefined -fno-omit-frame-pointer $(HEATDEF)
.PHONY: all run bands unit words clean
all: run

run: bands unit words
	@echo "all host tests passed"

# gen/bank.py (the schematic's filter-bank table) against test/gen/band_table.h, which sim.c's switch model uses
bands:
	$(PYTHON) ../tools/band_table.py --check

unit: $(B)/unit_tests
	./$(B)/unit_tests

words:
	$(PYTHON) test_lmx2572_words.py

$(B)/unit_tests: $(FWSRC) $(SIMSRC) $(TESTSRC) $(wildcard *.h ../src/*.h ../src/gen/*.h gen/*.h)
	@mkdir -p $(B)
	$(HOSTCC) $(CFLAGS) $(FWSRC) $(SIMSRC) $(TESTSRC) -o $@ -lm

clean:
	rm -rf build build_1r2 build_rp13 build_1r2_rp13 build_rp14 build_1r2_rp14 build_rp15 build_1r2_rp15 *.o
