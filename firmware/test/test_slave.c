/* test_slave.c - the host's I2C protocol through the real interrupt handler (host_i2c_isr.c) and the STM32 slave model,
 * driven as the FPGA's master drives it (gateware/firmware/hw_soc.c: a sub-address write, STOP, a read, STOP; or a
 * repeated START).  The pod's DNA tests (test_dna.c) are gone with the DNA; their protocol checks are here, on the
 * registers: the fixed address, the pointer rules, every read length, the reserved space. */
#include <string.h>
#include "t.h"
#include "sim.h"
#include "app.h"
#include "regs.h"
#include "host_slave.h"
#include "sensors.h"

static void t_fixed_address(void)
{
    /* the slave answers at 0x31 from app_init(), with no R_GA and no wait for a scan */
    uint8_t z[2] = { 0x40, 0x00 };
    sim_boot();
    CHECK_EQ(app_view()->i2c_addr, HOST_I2C_ADDR);
    CHECK_EQ(HOST_I2C_ADDR, 0x31);
    CHECK_EQ(i2cs_model_addr(), 0x31);
    CHECK_EQ(bus_write(0x31, z, 2), 2);             /* before the first main-loop pass */
    sim_run_ms(1);
    CHECK_EQ(pod_reg32(REG_ID), POD_ID);
    /* and only there: the pod's other DNA addresses (0x30-0x3F) are not this board's */
    for (int a = 0x30; a <= 0x3F; a++)
        if (a != 0x31)
            CHECK_EQ(bus_write((uint8_t)a, z, 2), -1);
    /* whatever the USB-C's CC lines read (on the pod PA0/PA1 were R_GA and VIO_MON; here U1204 reads the CC lines since
     * 2026-11-27, and PA0/PA1 are unconnected) */
    static const double cc[] = { 0, 150, 420, 920, 1680, 3300 };
    for (unsigned i = 0; i < sizeof cc / sizeof cc[0]; i++) {
        sim_reset();
        env.cc_mv[0] = cc[i];
        env.cc_mv[1] = 3300 - cc[i];
        app_init();
        sim_run_ms(50);
        CHECK_EQ(i2cs_model_addr(), 0x31);
        CHECK_EQ(pod_reg32(REG_ID), POD_ID);
    }
    /* FAULTS[8] (the pod's "no valid R_GA") is reserved and reads 0 */
    sim_boot();
    sim_run_ms(100);
    CHECK_EQ(pod_reg16(REG_FAULTS) & (1u << 8), 0);
    CHECK_EQ(i2cs_model_errors(), 0);
}

static void t_identity(void)
{
    sim_boot();
    sim_run_ms(10);
    CHECK_EQ(pod_reg32(REG_ID), 0x44434852);         /* "DCHR", as the pod: the gateware's probe matches */
    CHECK_EQ(pod_reg16(REG_VERSION), (FW_VERSION_MAJOR << 8) | FW_VERSION_MINOR);
    CHECK_EQ(FW_VERSION_MAJOR, 1);                   /* 1.x: DroneChirp-ECP5; the pod's firmware is 0.x */
    /* the pod's DNA firmware registers (0x0000-0x0005) and its DNA image (0x8000) are gone: 0xFF */
    uint8_t b[8];
    CHECK_EQ(pod_read(0x0000, b, 8), 8);
    for (int i = 0; i < 8; i++)
        CHECK_EQ(b[i], 0xFF);
    CHECK_EQ(pod_read(0x8000, b, 8), 8);
    for (int i = 0; i < 8; i++)
        CHECK_EQ(b[i], 0xFF);
}

static void t_read_lengths(void)
{
    /* every read length 1..32 from many starting points matches the register file, across the end of the pod's map,
     * the ECP5 block, the sensors' block (0x4200) and past it (0xFF) */
    sim_boot();
    sim_run_ms(SIM_BOOT_MS + 600);
    uint8_t want[0x2A0];
    for (unsigned o = 0; o < sizeof want; o++)
        want[o] = host_read_byte((uint16_t)(0x4000 + o));
    env.i2c2_busy_polls = 0;
    for (int len = 1; len <= 32; len++) {
        for (int start = 0x00; start < 0x280; start += 37) {
            uint8_t b[32];
            CHECK_EQ(pod_read((uint16_t)(0x4000 + start), b, len), len);
            for (int i = 0; i < len; i++) {
                int o = start + i;
                /* registers the main loop rewrites between reads (uptime, telemetry) are compared loosely: the
                 * point is the addressing, so only the static ones are checked */
                if (o < 0x08 || (o >= 0x80 && o < 0x100) || o >= REGS_SIZE + SENS_SIZE ||
                    (o >= REGS_SIZE + SENS_INFO && o < REGS_SIZE + SENS_INFO + 2))
                    CHECK_EQ(b[i], want[o]);
            }
        }
    }
    CHECK_EQ(i2cs_model_errors(), 0);
}

static void t_pointer_rules(void)
{
    uint8_t b[16], c[16];
    sim_boot();
    sim_run_ms(30);
    /* consecutive reads continue from where the last one stopped: the byte the STM32 fetched ahead is not lost */
    CHECK_EQ(pod_read(0x4000, b, 2), 2);
    CHECK_EQ(bus_read(0x31, c, 2), 2);
    CHECK(memcmp(b, "RH", 2) == 0);                 /* "DCHR", little-endian */
    CHECK(memcmp(c, "CD", 2) == 0);
    /* a repeated-START read (write, Sr, read) */
    uint8_t a[2] = { 0x40, 0x00 };
    CHECK_EQ(bus_write_read(0x31, a, 2, b, 4), 4);
    CHECK(memcmp(b, "RHCD", 4) == 0);
    CHECK_EQ(bus_read(0x31, c, 2), 2);               /* and the pointer carries on: VERSION */
    CHECK_EQ(c[0] | (c[1] << 8), (FW_VERSION_MAJOR << 8) | FW_VERSION_MINOR);
    /* a one-byte write is not a sub-address: ignored, the pointer stays */
    uint8_t one = 0x41;
    CHECK_EQ(bus_write(0x31, &one, 1), 1);
    CHECK_EQ(host_slave_stats()->short_writes, 1);
    /* a long read (more than 32) keeps going, past the snapshot into live bytes */
    uint8_t big[64];
    CHECK_EQ(pod_read(0x4080, big, 64), 64);
    for (int i = 0; i < 64; i++)
        CHECK_EQ(big[i], regs_read_live((uint16_t)(0x80 + i)));
    /* the ECP5 block is reached through the same two-byte sub-address: 0x4100 is POWER_SOURCE */
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), app_view()->source);
    CHECK_EQ(i2cs_model_errors(), 0);
}

static void t_writes_outside(void)
{
    uint8_t junk[8] = { 1, 2, 3, 4, 5, 6, 7, 8 }, got[8];
    sim_boot();
    sim_run_ms(30);
    uint32_t ign = host_slave_stats()->ignored_writes;
    CHECK_EQ(pod_write(0x8000, junk, 8), 8);           /* acknowledged ... */
    CHECK_EQ(host_slave_stats()->ignored_writes, ign + 8);
    CHECK_EQ(pod_read(0x8000, got, 8), 8);              /* ... and dropped */
    for (int i = 0; i < 8; i++)
        CHECK_EQ(got[i], 0xFF);
    CHECK_EQ(pod_write(0x4200, junk, 2), 2);            /* just past the register file */
    CHECK_EQ(host_slave_stats()->ignored_writes, ign + 10);
    /* the ECP5 block is read-only: every byte written there counts in BAD_WRITES and changes nothing */
    sim_run_ms(SIM_BOOT_MS);
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES), src = pod_reg16(REG_POWER_SOURCE), cap = pod_reg16(REG_HEATER_CAP_MW);
    CHECK_EQ(pod_write(0x4000 + REG_POWER_SOURCE, junk, 8), 8);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 8);
    CHECK_EQ(pod_reg16(REG_POWER_SOURCE), src);
    CHECK_EQ(pod_reg16(REG_HEATER_CAP_MW), cap);
}

static void t_isr_is_short(void)
{
    /* each I2C event costs one pass of the handler: no waiting anywhere in the slave path */
    uint8_t b[32];
    sim_boot();
    sim_run_ms(30);
    uint32_t c0 = i2cs_isr_calls();
    CHECK_EQ(pod_read(0x4000, b, 32), 32);
    uint32_t calls = i2cs_isr_calls() - c0;
    /* write: ADDR + 2 RXNE + STOPF = 4; read: ADDR + 33 TXIS + NACKF + STOPF = 36 */
    CHECK(calls <= 40);
    /* and the main loop never holds the CPU long (the PLL's SPI burst is the longest) */
    sim_run_ms(500);
    CHECK(sim_max_poll_us < 2000);
}

TESTS(slave_tests) = {
    T(t_fixed_address), T(t_identity), T(t_read_lengths), T(t_pointer_rules), T(t_writes_outside), T(t_isr_is_short),
    { 0, 0 },
};
