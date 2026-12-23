#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>
#include <zephyr/net/net_if.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/drivers/sensor.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PEER_ADDR  "192.168.50.1"
#define TLM_PORT   5005
#define CMD_PORT   5006

static atomic_t period_ms = ATOMIC_INIT(100);
static atomic_t n_avg     = ATOMIC_INIT(64);
static atomic_t overruns  = ATOMIC_INIT(0);
static K_SEM_DEFINE(net_ready, 0, 1);

/* ---------- command handling ---------- */
static int handle_cmd(char *cmd, char *reply, size_t len)
{
	char *nl = strpbrk(cmd, "\r\n");
	if (nl) *nl = '\0';
	char *arg = strchr(cmd, ' ');
	long v = 0;
	if (arg) { *arg++ = '\0'; v = strtol(arg, NULL, 10); }

	if (strcmp(cmd, "rate") == 0) {
		if (!arg || v < 1 || v > 100)
			return snprintf(reply, len, "ERR rate must be 1..100 Hz\n");
		atomic_set(&period_ms, 1000 / v);
		return snprintf(reply, len, "OK rate=%ld Hz (period %d ms)\n",
				v, (int)atomic_get(&period_ms));
	} else if (strcmp(cmd, "avg") == 0) {
		if (!arg || v < 1 || v > 256)
			return snprintf(reply, len, "ERR avg must be 1..256\n");
		atomic_set(&n_avg, v);
		return snprintf(reply, len, "OK avg=%ld\n", v);
	} else if (strcmp(cmd, "status") == 0) {
		return snprintf(reply, len, "OK period=%d ms avg=%d overruns=%d uptime=%u ms\n",
				(int)atomic_get(&period_ms), (int)atomic_get(&n_avg),
				(int)atomic_get(&overruns), (uint32_t)k_uptime_get());
	} else if (strcmp(cmd, "help") == 0) {
		return snprintf(reply, len, "OK commands: rate <1-100>, avg <1-256>, status\n");
	}
	return snprintf(reply, len, "ERR unknown command '%s' (try help)\n", cmd);
}

static void cmd_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1); ARG_UNUSED(p2); ARG_UNUSED(p3);
	k_sem_take(&net_ready, K_FOREVER);       /* wait until main says link is up */

	int s = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	struct sockaddr_in me = {0};
	me.sin_family = AF_INET;
	me.sin_port = htons(CMD_PORT);           /* any local address */
	if (s < 0 || zsock_bind(s, (struct sockaddr *)&me, sizeof(me)) < 0) {
		printk("cmd socket failed: %d\n", errno);
		return;
	}
	printk("command channel on port %d\n", CMD_PORT);

	char rx[64], tx[96];
	while (1) {
		struct sockaddr_in from;
		socklen_t fl = sizeof(from);
		int n = zsock_recvfrom(s, rx, sizeof(rx) - 1, 0,
				       (struct sockaddr *)&from, &fl);
		if (n <= 0) continue;
		rx[n] = '\0';
		int m = handle_cmd(rx, tx, sizeof(tx));
		zsock_sendto(s, tx, m, 0, (struct sockaddr *)&from, fl);
		printk("cmd -> %s", tx);
	}
}
K_THREAD_DEFINE(cmd_tid, 2048, cmd_thread, NULL, NULL, NULL, 7, 0, 0);

/* ---------- telemetry (main thread) ---------- */
int main(void)
{
	const struct device *temp = DEVICE_DT_GET(DT_NODELABEL(die_temp));
	if (!device_is_ready(temp)) printk("die_temp not ready\n");

	struct net_if *iface = net_if_get_default();
	int64_t t0 = k_uptime_get();
	while (!net_if_is_up(iface) || !net_if_is_carrier_ok(iface)) {
		k_sleep(K_MSEC(50));
	}
	k_sleep(K_MSEC(200));
	printk("link up after %u ms\n", (uint32_t)(k_uptime_get() - t0));
	k_sem_give(&net_ready);                  /* release the command thread */

	struct sockaddr_in peer = {0};
	peer.sin_family = AF_INET;
	peer.sin_port = htons(TLM_PORT);
	zsock_inet_pton(AF_INET, PEER_ADDR, &peer.sin_addr);
	int sock = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	if (sock < 0) { printk("socket failed: %d\n", errno); return 0; }

	uint32_t seq = 0;
	int64_t next = k_uptime_get();
	char buf[80];

	while (1) {
		int navg = (int)atomic_get(&n_avg);
		struct sensor_value t;
		int64_t sum_uc = 0;
		int n_ok = 0;
		for (int i = 0; i < navg; i++) {
			if (sensor_sample_fetch(temp) == 0 &&
			    sensor_channel_get(temp, SENSOR_CHAN_DIE_TEMP, &t) == 0) {
				sum_uc += (int64_t)t.val1 * 1000000 + t.val2;
				n_ok++;
			}
		}
		int32_t mc = n_ok ? (int32_t)(sum_uc / n_ok / 1000) : 0;

		int len = snprintf(buf, sizeof(buf), "seq=%u t_ms=%u temp_c=%d.%03d n=%d\n",
				   seq, (uint32_t)k_uptime_get(), mc / 1000, mc % 1000, n_ok);
		if (zsock_sendto(sock, buf, len, 0,
				 (struct sockaddr *)&peer, sizeof(peer)) < 0) {
			printk("sendto error: %d\n", errno);
		}
		seq++;

		next += atomic_get(&period_ms);
		int64_t now = k_uptime_get();
		if (next < now) {                   /* missed the slot: resync, count it */
			next = now;
			atomic_inc(&overruns);
		}
		k_sleep(K_TIMEOUT_ABS_MS(next));
	}
}
