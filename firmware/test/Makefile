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
FWSRC    := ../src/app.c ../src/heater.c ../src/lmx2572.c ../src/pe43711.c ../src/regs.c \
            ../src/host_i2c_isr.c ../src/host_slave.c ../src/telemetry.c ../src/tmp117.c \
            ../src/sensbus.c ../src/monitor.c ../src/sensors.c
SIMSRC   := sim.c sim_sensors.c i2c_slave_model.c
TESTSRC  := test_main.c test_slave.c test_regs.c test_lmx2572.c test_pe43711.c test_tmp117.c test_app.c test_band.c \
            test_monitor.c test_power.c test_sensors.c test_heater.c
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
	rm -rf build build_1r2 *.o
