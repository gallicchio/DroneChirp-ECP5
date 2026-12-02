/* DroneChirp-ECP5 firmware: the board's bare-metal program on the VexRiscv.  The LiteX BIOS levels the SDRAM
 * clock, then copies this image from the SPI flash (FLASH_FIRMWARE_OFFSET) to the SDRAM and runs it.
 *
 * At power-up: the flash config (or the defaults); the network (static addresses from the config; the Etherbone
 * core's too); the pod's S lines low (TX_EN off, RX_SEL loopback, LNAs off) and the delay at its default; the boot
 * patterns from flash; nothing transmits (P23: the eye scan, TX_EN and a start only on command).
 * Then: the UDP command server (cmd.c, tools/proto.py) on config.udp_port, forever. */
#include <stdio.h>
#include <string.h>
#include <irq.h>
#include <uart.h>
#include <system.h>
#include <generated/csr.h>
#include <generated/soc.h>
#include <libliteeth/udp.h>
#ifdef ETH_WITH_DHCP
#include <libliteeth/dhcp.h>
#endif
#include "hw.h"
#include "cmd.h"
#include "clocks.h"
#include "config.h"
#include "lanes.h"
#include "patterns.h"
#include "eyescan.h"
#include "pmcu.h"
#include "safety.h"

static uint16_t peer_port;

static void send_cb(const uint8_t *d, uint32_t n)
{
	memcpy(udp_get_tx_buffer(), d, n);
	udp_reply(cfg.udp_port, peer_port, n);
}

static void rx_cb(uint32_t src_ip, uint16_t src_port, uint16_t dst_port, void *data, uint32_t length)
{
	static uint8_t req[1600];
	if (dst_port != cfg.udp_port || length > sizeof(req))
		return;
	memcpy(req, data, length);          /* the RX slot is reused: copy before anything is sent */
	peer_port = src_port;
	uint32_t n = cmd_handle(req, length, send_cb);
	if (n)
		send_cb(cmd_reply(), n);
}

static void print_ip(const char *what, uint32_t ip)
{
	printf("%s %d.%d.%d.%d", what, (int)(ip >> 24), (int)(ip >> 16) & 255, (int)(ip >> 8) & 255, (int)ip & 255);
}

static void boot_sequence(void)
{
	struct pat_result r;
	for (int ln = 0; ln < 2; ln++) {
		uint16_t slot = ln ? cfg.boot_slot1 : cfg.boot_slot0;
		if (slot != NO_SLOT) {
			int st = pat_from_flash(ln, slot, ln ? cfg.boot_p0_1 : cfg.boot_p0_0, &r);
			printf("lane %d: pattern slot %d: %s (%lu bits)\n", ln, slot, st ? "FAILED" : "loaded",
			       (unsigned long)r.nbits);
			if (!st) { lanecfg[ln].source = 0; lane_apply(ln); }
		}
	}
	uint32_t t0 = hw_us();
	while (!DCU_TX_READY(hw_dcu_status()) && hw_us() - t0 < 3000000)
		hw_delay_us(1000);
	printf("DCU: %s (status 0x%08lx)\n", DCU_TX_READY(hw_dcu_status()) ? "TX ready" : "TX NOT READY (refclk?)",
	       (unsigned long)hw_dcu_status());
	/* P23 (docs/PARITY.md, Jason 2026-11-25): nothing radiates at power-up.  No eye scan, no TX_EN, no pattern
	 * start here: they run only on command (UDP, the host tool, MAVLink's pre-takeoff check; docs/MAVLINK.md 3).
	 * The delay word stays at cfg.delay_default until a check centres it. */
	printf("TX: off (P23: transmission only on command)\n");
}

int main(void)
{
#ifdef CONFIG_CPU_HAS_INTERRUPT
	irq_setmask(0);
	irq_setie(1);
#endif
	uart_init();
	printf("\nDroneChirp-ECP5 firmware 1.0: %s\n", hw_ident());
	printf("config: %s\n", config_load() ? "defaults (flash empty or invalid)" : "from flash");
	/* The golden region's block protection in the flash itself (safety.c): written only if it differs */
	{
		static const char *const fp_name[] = {"not read", "set (left alone)", "SET NOW (written, verified)",
		                                      "WRITE DID NOT TAKE", "LOCKED (SRL) until power-off",
		                                      "NO ANSWER", "not as wanted"};
		struct flash_prot fp;
		int s = flash_protect(1, &fp);
		printf("flash: golden region 0x%06lx-0xffffff protection %s; SR1 0x%02x SR2 0x%02x SR3 0x%02x%s%s\n",
		       (unsigned long)hw_flash_offset("golden"), fp_name[s < 7 ? s : 0], fp.sr1, fp.sr2, fp.sr3,
		       fp.problems & FPP_CMP ? " CMP!" : "", fp.problems & FPP_NOQE ? " QE CLEAR!" : "");
	}
	hw_pod_set(0, 0, 0, 0);                  /* the delay chip's lines stay low until the pMCU's PLL locks (below) */
	for (int ln = 0; ln < 2; ln++)
		lane_apply(ln);
	hw_eb_addr(cfg.eb_mac, cfg.eb_ip);
	/* P24: DHCP first, then the fixed address (cfg.ip, default 192.168.10.50) after libliteeth's tries (5 a stage,
	 * about 10 s in all); `config set dhcp=0` skips it.  No lease renewal: the address is kept until a reboot. */
	net_ip = cfg.ip;
	net_dhcp = 0;
#ifdef ETH_WITH_DHCP
	if (cfg.dhcp) {
		uint32_t got = 0;
		printf("DHCP ...\n");
		if (dhcp_resolve(cfg.mac, &got) == 0 && got) {
			net_ip = got;
			net_dhcp = 1;
		} else
			printf("DHCP: no answer, the fixed address\n");
	}
#endif
	udp_start(cfg.mac, net_ip);
	udp_set_callback(rx_cb);
	print_ip(net_dhcp ? "IP (DHCP)" : "IP", net_ip);
	printf(" port %u, ", cfg.udp_port);
	print_ip("Etherbone", cfg.eb_ip);
	printf(" port 1234; pMCU at 0x%02x\n", cfg.pmcu_addr);
	uint16_t id[2];
	if (pod_read16(0, &id[0]) == 0 && pod_read16(2, &id[1]) == 0)
	{
		printf("pMCU: ID 0x%04x%04x%s\n", id[1], id[0], (id[0] | id[1] << 16) == POD_ID_VALUE ? "" : " (not DCHR)");
		if (!cfg.alert_usb_limit && pod_alert_usb_limit(0) == 0)
			printf("pMCU: alerts on faults only (CONTROL[10] cleared: ALERT_LATCH skips the USB heater limit)\n");
	}
	else
		printf("pMCU: no answer at 0x%02x\n", cfg.pmcu_addr);
	/* The delay chip: drive it only once the pMCU reports the PLL locked (docs/INTERFACES.md 1); up to 5 s */
	uint32_t t0 = hw_us();
	int lk;
	while ((lk = pod_pll_locked()) != 1 && hw_us() - t0 < 5000000)
		hw_delay_us(50000);
	if (lk == 1) {                                  /* the word goes over I2C to its TCA6416A (delay.c) */
		hw_delay_enable(1);
		if (!hw_delay_enabled())
			printf("PLL locked, but the delay chip's expander (U107, 0x%02x) does not answer: held off\n",
			       HW_DELAY_I2C_ADDR);
		else if (hw_delay_set(cfg.delay_default, 0, 0))
			printf("PLL locked: delay chip on, but the word %u was not acknowledged\n", cfg.delay_default);
		else
			printf("PLL locked: delay chip on (U107, 0x%02x), word %u\n", HW_DELAY_I2C_ADDR, cfg.delay_default);
	} else
		printf("PLL %s: delay chip held off (no eye scan)\n", lk < 0 ? "status unreadable" : "not locked");
	boot_sequence();
	printf("ready\n");
	for (;;) {
		wdt_service();                          /* WDT_KICK's lease, every 100 ms (cores/wdt.py) */
		udp_service();
		clocks_poll();
		pod_power_poll();
		pod_alert_poll();                       /* 10 Hz: STATUS and ALERT_LATCH (ALERT_N's place) */
		if (cmd_reboot_pending) {
			busy_wait(10);
			hw_reboot();
		}
	}
	return 0;
}
