/* The command server: one request in, its reply in cmd_reply(); multi-packet replies go out through `send`. */
#ifndef CMD_H
#define CMD_H
#include <stdint.h>
typedef void (*cmd_send_fn)(const uint8_t *data, uint32_t len);
uint32_t cmd_handle(const uint8_t *req, uint32_t len, cmd_send_fn send);   /* reply length, 0 = none */
const uint8_t *cmd_reply(void);
extern uint16_t pat_save_slot[2];
extern int cmd_reboot_pending;
extern uint32_t net_ip;                 /* the address in use: DHCP's or cfg.ip (P24) */
extern int net_dhcp;
#endif
