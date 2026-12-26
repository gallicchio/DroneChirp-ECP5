# The firmware's command server on a PC (gcc), for tools/test_dctx_ecp5.py.
CFLAGS = -O1 -g -Wall -Wextra -Wno-unused-parameter -std=gnu11 -I..
SRC = sim_device.c hw_sim.c stm32_bl.c ../delay.c ../cmd.c ../config.c ../patterns.c ../memcheck.c ../pmcu.c ../eyescan.c ../lanes.c ../dc_crc32.c ../clocks.c ../safety.c ../recover.c
sim_device: $(SRC) ../*.h *.h
	$(CC) $(CFLAGS) -o $@ $(SRC) -lm
clean:
	rm -f sim_device
