# DroneChirp-ECP5 firmware for the SoC's VexRiscv, built against a LiteX build's libraries and headers:
#   make SOC=../build/45F_5g            -> build/45F_5g/firmware.bin, firmware.fbi (the BIOS's flash-boot image)
# The flash map (soc.py FLASH): firmware.fbi at 0x200000, a pMCU image at 0x2C0000, the config at 0x2F0000, patterns
# 0x300000-0xDFFFFF, the golden region (block-protected) 0xE00000-0xFFFFFF.
SOC ?= ../build/45F_5g
BUILD_DIR := $(abspath $(SOC))
include $(BUILD_DIR)/software/include/generated/variables.mak
include $(SOC_DIRECTORY)/software/common.mak

OUT := build/$(notdir $(BUILD_DIR))
OBJECTS := crt0.o main.o hw_soc.o delay.o cmd.o config.o patterns.o memcheck.o pmcu.o eyescan.o lanes.o dc_crc32.o clocks.o safety.o recover.o \
           eth_udp.o eth_dhcp.o
# P24: the firmware's own build of libliteeth's UDP and DHCP, with broadcast receive and the DHCP client on: the
# SoC's library (and so the BIOS in the bitstream's ROM) is left as built.  Linked before -lliteeth, so these win.
ETH_DEFS := -DETH_UDP_BROADCAST -DETH_WITH_DHCP
OBJS := $(addprefix $(OUT)/,$(OBJECTS))
CFLAGS += -I$(CURDIR) -Wall -Wno-missing-prototypes -DETH_WITH_DHCP
FWLIBS := libc libcompiler_rt libbase liblitespi libliteeth

all: $(OUT)/firmware.fbi

$(OUT):
	mkdir -p $(OUT)

$(OUT)/firmware.elf: $(OBJS) linker.ld
	$(CC) $(LDFLAGS) -T linker.ld -N -o $@ $(OBJS) \
		$(FWLIBS:%=-L$(BUILD_DIR)/software/%) \
		-Wl,--start-group $(FWLIBS:lib%=-l%) -Wl,--end-group \
		-Wl,--gc-sections -Wl,-Map,$@.map

$(OUT)/firmware.bin: $(OUT)/firmware.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/firmware.fbi: $(OUT)/firmware.bin
	$(PYTHON) $(SOC_DIRECTORY)/software/crcfbigen.py -f -l $< -o $@

$(OUT)/crt0.o: $(CPU_DIRECTORY)/crt0.S | $(OUT)
	$(assemble)

$(OUT)/%.o: %.c *.h | $(OUT)
	$(compile)

$(OUT)/eth_udp.o: $(LIBLITEETH_DIRECTORY)/udp.c | $(OUT)
	$(CC) -c $(CFLAGS) $(ETH_DEFS) $< -o $@

$(OUT)/eth_dhcp.o: $(LIBLITEETH_DIRECTORY)/dhcp.c | $(OUT)
	$(CC) -c $(CFLAGS) $(ETH_DEFS) $< -o $@

clean:
	rm -rf build

.PHONY: all clean
