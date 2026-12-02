/* The firmware on a PC: the command server (cmd.c and everything under it) on hw_sim.c, answering UDP on
 * 127.0.0.1.  tools/test_dctx_ecp5.py starts it and runs the host tool against it.
 *     ./sim_device [port]          prints "READY <port>" when it listens */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include "../cmd.h"
#include "../config.h"
#include "../lanes.h"
#include "../hw.h"
#include "../pmcu.h"
#include "../safety.h"

void sim_init(void);
static int sock;
static struct sockaddr_in peer;
static socklen_t peer_len;

static void send_cb(const uint8_t *d, uint32_t n)
{
	sendto(sock, d, n, 0, (struct sockaddr *)&peer, peer_len);
	usleep(20);                                 /* the firmware paces its stream: give the host's socket time */
}

int main(int argc, char **argv)
{
	int port = argc > 1 ? atoi(argv[1]) : 0;
	sim_init();
	config_load();                              /* empty flash: the defaults */
	flash_protect(1, NULL);                     /* as main.c: the golden region's block protection */
	net_ip = cfg.ip;                            /* the model has no DHCP server: the fixed fallback */
	for (int ln = 0; ln < 2; ln++)
		lane_apply(ln);
	hw_delay_enable(1);                         /* the model's pMCU reports its PLL locked */
	hw_delay_set(cfg.delay_default, 0, 0);
	sock = socket(AF_INET, SOCK_DGRAM, 0);
	struct sockaddr_in a = {0};
	a.sin_family = AF_INET;
	a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	a.sin_port = htons(port);
	if (bind(sock, (struct sockaddr *)&a, sizeof(a))) { perror("bind"); return 1; }
	socklen_t al = sizeof(a);
	getsockname(sock, (struct sockaddr *)&a, &al);
	int rcv = 4 << 20;
	setsockopt(sock, SOL_SOCKET, SO_SNDBUF, &rcv, sizeof(rcv));
	printf("READY %d\n", ntohs(a.sin_port));
	fflush(stdout);
	static uint8_t buf[2048];
	for (;;) {
		peer_len = sizeof(peer);
		ssize_t n = recvfrom(sock, buf, sizeof(buf), 0, (struct sockaddr *)&peer, &peer_len);
		if (n <= 0) continue;
		wdt_service();                          /* the main loop's lease and polls, between packets */
		pod_power_poll();
		pod_alert_poll();
		uint32_t l = cmd_handle(buf, (uint32_t)n, send_cb);
		if (l) sendto(sock, cmd_reply(), l, 0, (struct sockaddr *)&peer, peer_len);
		if (cmd_reboot_pending) {               /* a reboot: the firmware starts again from the flash config */
			cmd_reboot_pending = 0;
			config_load();
		}
	}
}
