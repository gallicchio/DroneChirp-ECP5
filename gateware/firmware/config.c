/* The flash configuration: network addresses, the pMCU's I2C address, what to do at power-up. */
#include <string.h>
#include "config.h"
#include "dc_crc32.h"
#include "hw.h"

struct dc_config cfg;

#define IP(a, b, c, d) (((uint32_t)(a) << 24) | ((uint32_t)(b) << 16) | ((uint32_t)(c) << 8) | (uint32_t)(d))

void config_defaults(struct dc_config *c)
{
	static const uint8_t mac[6] = {0x02, 0x00, 0x00, 0xDC, 0xE5, 0x00};     /* locally administered */
	static const uint8_t eb_mac[6] = {0x02, 0x00, 0x00, 0xDC, 0xE5, 0x01};
	memset(c, 0, sizeof(*c));
	c->magic = CONFIG_MAGIC;
	c->version = 3;                               /* 2: alert_usb_limit; 3: dhcp, 192.168.10.x (P24) */
	c->udp_port = PROTO_PORT;
	c->ip = IP(192, 168, 10, 50);                 /* P24: the fixed fallback after DHCP (the pod: .51) */
	c->netmask = IP(255, 255, 255, 0);
	c->gateway = IP(192, 168, 10, 1);
	c->eb_ip = IP(192, 168, 10, 150);             /* Etherbone's hardware core: static (no DHCP) */
	memcpy(c->mac, mac, 6);
	memcpy(c->eb_mac, eb_mac, 6);
	uint8_t id[8];
	if (hw_flash_uid(id) == 0) {                  /* two boards on one network: the same address on both would lose packets on
	                                                 both (2026-12-24).  24 bits of the flash's number go in the middle */
		uint32_t h = dc_crc32(0, id, sizeof(id));
		for (int i = 0; i < 3; i++)
			c->mac[1 + i] = c->eb_mac[1 + i] = (uint8_t)(h >> (8 * i));
	}
	c->pmcu_addr = 0x31;          /* the pod's DNA address on the Brain-1; set to the board's (no R_GA here) */
	c->boot_eyescan = 0;          /* P23: nothing transmits at power-up (CFG_SET refuses anything else) */
	c->boot_start_mode = 0xFF;    /* 0xFF: do not start at power-up; else a START mode */
	c->boot_txen = 0;
	c->alert_usb_limit = 1;
	c->dhcp = 1;                                  /* P24: DHCP first */                       /* the pMCU's default (CONTROL 0x0706) */
	c->boot_slot0 = NO_SLOT;
	c->boot_slot1 = NO_SLOT;
	c->delay_default = 512;
	c->es_start = 480;            /* 64 steps of ~10 ps: 640 ps, more than three 200 ps eyes */
	c->es_stop = 543;
	c->es_step = 1;
	c->es_settle_us = 2000;       /* > TN-02206 Table 8.3's 500 us loss-of-lock detection */
	c->es_dwell_us = 5000;        /* 25 Mbit a lane a step at 5 Gb/s */
	config_seal(c);
}

void config_seal(struct dc_config *c)
{
	c->crc32 = dc_crc32(0, c, offsetof(struct dc_config, crc32));
}

int config_valid(const struct dc_config *c)
{
	return c->magic == CONFIG_MAGIC && c->crc32 == dc_crc32(0, c, offsetof(struct dc_config, crc32));
}

int config_load(void)
{
	struct dc_config c;
	if (hw_flash_read(hw_flash_offset("config"), &c, sizeof(c)) == 0 && config_valid(&c)) {
		cfg = c;
		return 0;
	}
	config_defaults(&cfg);
	return 1;
}

int config_save(void)
{
	uint32_t off = hw_flash_offset("config");
	config_seal(&cfg);
	if (hw_flash_erase(off, 4096))
		return -1;
	if (hw_flash_write(off, &cfg, sizeof(cfg)))
		return -1;
	struct dc_config back;
	hw_flash_read(off, &back, sizeof(back));
	const uint8_t *a = (const uint8_t *)&back, *b = (const uint8_t *)&cfg;
	for (unsigned i = 0; i < sizeof(cfg); i++)      /* (LiteX's minimal libc has no memcmp) */
		if (a[i] != b[i])
			return -1;
	return 0;
}
