/* app.c - the board's supervisor (DroneChirp-ECP5; the pod's, with its SYZYGY parts taken out: CHANGES-ecp5.md).
 *
 * With no host at all, from power-up:
 *   - outputs muted (FF_EN_A/B low), the LMK1D1204's IN_SEL high-impedance (REFCLK and P2C_CLK static), heaters
 *     at zero;
 *   - the I2C1 slave answers at once, at HOST_I2C_ADDR (0x31): the FPGA is the master;
 *   - +3V3_PLL in range on U410 (a reading MON_INA_FRESH_MS after +5V came up; without U410, +5V in range for
 *     LDO_SETTLE_MS): PLL_CE high, the LMX2572 programmed for REF_HZ (10 MHz), trying 25/50/100 MHz in turn until one
 *     locks (unless the host has written REF_HZ); and both attenuators set to ATTEN_A/B (31.75 dB at power-up).  A
 *     +5V scan out of range parks the PLL and its SPI at once;
 *   - once the PLL is ready, IN_SEL is driven and REFCLK and P2C_CLK run (CONTROL[2]).  The pod waited for its
 *     carrier's VIO as well; this board has no VIO, and +3V3 is up before the pMCU runs;
 *   - the four heater loops start (CONTROL[1] defaults to 1), loop k on TMP117 k, within the cap the power source
 *     allows: 7.2 W on the drone, on USB-C alone what the source's CC advertisement (read by U1204, an ADS7128 beside
 *     the connector, since 2026-11-27: sensors.c) and VBUS's current leave (the limiter below), nothing until the
 *     first telemetry cycle has said which.
 * ALERT_N is gone (2026-11-27, the coordinator's item 4): the FPGA polls STATUS and ALERT_LATCH over I2C instead.  The
 * latch takes what the pin used to show: the events always latched, and lock loss, zone excursion, the USB limit and
 * the slow ADC's alarm only while CONTROL[8], [9], [10], [11] are set.  So ALERT_LATCH != 0 is exactly the old "ALERT_N
 * low", and the host clears it by writing 1s to it.
 * The flip-flops run when AND(TX_EN, FF_EN_x) is high: FF_EN_A/B high = run (100 k pull-downs keep them muted while
 * the pMCU is in reset).  The pMCU's half needs CONTROL[0] from the host, lock, no over-temperature and the end of
 * warm-up; TX_EN (PA12, the FPGA's ball directly) is the other half.
 * The FPGA can also reset the pMCU (PMCU_NRST, open drain on NRST).  Nothing here needs a long reset: the pins fall to
 * their pulls at once (muted, PLL_CE low, IN_SEL open), and the boot starts again from the top.  A reset does stop
 * REFCLK and P2C_CLK until the PLL is back, about LDO_SETTLE_MS later.
 * THERM_N (PB11) is the TMP117s' ALERT pins wire-ORed: low when a sensor is above 85 C (until it falls below
 * 80 C), and it cuts the heater PWMs in hardware.  The firmware reports it (STATUS[12]), latches it (not maskable)
 * and holds its loops off meanwhile.  tmp117.c programs those limits into the sensors' EEPROM at boot.
 * The LTC6957-1's input filter (REF_FILTA, PC6; FILTB is strapped high) follows the reference the PLL is programmed
 * for, unless the host has set it (REF_FILT).
 * Band select: each channel's V1/V2 lines (BAND_A_V1/V2 on PB12/PC15, BAND_B_V1/V2 on PB10/PC7) start where their
 * pulls hold them before the pMCU runs: channel A's up (H H, row C 900-1875 MHz), channel B's down (L L, row D
 * 200-1875 MHz; the channels are mirror images, so B's rows sit on other throws).  Both rows stop GNSS L1.  A host
 * write to BAND moves a channel only with that channel muted: FF_EN_x low, V1, V2 (BAND_EDGE_GAP_US later if both
 * move), a wait of BAND_SETTLE_US for its two PE42540s, FF_EN_x back as it was.  BAND_DRIVEN reports the rows the
 * lines now select.
 * The GNSS front ends (their LNAs, samplers and RX muxes) are the FPGA's: RX_SEL and GNSS_EN reach no pMCU pin.  The
 * pMCU only watches the LNAs' rail, +2V8_GNSS, on U411.  The TX LED shows TX_EN directly, in hardware. */
#include <string.h>
#include "app.h"
#include "board.h"
#include "config.h"
#include "heater.h"
#include "lmx2572.h"
#include "pe43711.h"
#include "regs.h"
#include "monitor.h"
#include "sensbus.h"
#include "host_slave.h"
#include "sensors.h"
#include "tmp117.h"

/* ALERT_LATCH bits use the STATUS positions of the conditions behind them */
#define AL_LOCK_LOST   ST_PLL_LOCKED
#define AL_ZONE        ST_ZONE_OK
#define AL_ALWAYS      (ST_RAIL_BAD | ST_OVERTEMP | ST_SENSOR_FAULT | ST_HEATER_FAULT | ST_THERM | ST_MON_FAULT | \
                        ST_GNSS_BAD)

static app_view_t v;
static uint16_t codes[ADC_NCH];
static int have_tm;
static uint8_t cc_cand, cc_count;               /* the USB-C class being debounced (CC_STABLE_READS) */
static uint8_t drone_count;                     /* drone readings in a row, while on USB (MON_BAD_CYCLES to switch) */
static float usb_cap_mw;                        /* the USB limiter's cap */
static uint32_t usb_cap_ms;                     /* when it was last updated */
static float fuse_cap_mw;                       /* F1301's input-current cap (config.h "F1301"), on the drone */
static uint32_t fuse_cap_ms;
static uint16_t source_cap_mw, cap_mw;          /* what the source allows; the cap in effect (with HEATER_MAX_MW) */
static uint8_t rail_bad_scans, rail_good_scans;
static uint8_t adc_rail_bad;            /* the ADC's check (every 5 ms): +5V, +2V5_CML, +3V3 */
static uint8_t v5_ok, v5_settled, v5_in_valid;  /* the ADC's +5V: in range now; in range for LDO_SETTLE_MS */
static uint32_t v5_in_since;
static uint8_t pll_rail_ok, rf_rail_ok, rf_was_ok;     /* +3V3_PLL, +3V3_RF up (rail_gates()) */
typedef struct { uint8_t on, n; } flag_t;              /* a condition held for MON_BAD_CYCLES cycles, either way */
static flag_t rail_flag[MRAIL_N], gnss_bad;
static uint8_t atten_pending;           /* bit 0 A, bit 1 B: to (re)send when the SPI and +3V3_RF are up */
static uint16_t last_losses;
static uint32_t overtemp_clear_since;
static uint8_t overtemp_clear_valid;
static uint32_t warmup_start;
static uint8_t warmup_done;
static uint8_t heaters_were_on;
static uint8_t zone_was_ok, zone_out;
static uint32_t heater_fault_since[HEATER_N];
static uint8_t heater_fault_timing[HEATER_N];
static uint16_t faults;
static uint32_t last_step_ms;
static uint8_t ref_from_host;
static uint16_t gain_pct = 100;
static uint8_t band_now;                /* BAND's layout: the rows V1/V2 now select */
#ifdef HEAT_ARM_PIN
static uint8_t heat_armed;              /* HEAT_ARM is high (config.h "the heater arm line"); low again only by a reset */
#else
#define heat_armed 1                    /* no arm line on this board: THERM_N's pull-up is always fed */
#endif
#ifdef HEAT_SUPPLY_GATED
static uint8_t heat_supply_up;          /* rp16: armed and untripped for HEAT_SUPPLY_SETTLE_MS, so +5V_HEAT is there */
static uint8_t heat_supply_cand;
static uint32_t heat_supply_since;
#endif
/* the stuck-loop trip (config.h HEATER_STUCK_*): latched until a reset */
static uint8_t stuck_mask, stuck_timing[HEATER_N];
static uint32_t stuck_since[HEATER_N];
/* the command keys (REG_BOOT_KEY): the watchdog test, and identify's LED flashing until identify_until */
static uint8_t wdt_test, identifying;
static uint32_t identify_until;
/* "a loop at its floor or its limit" and "ready to map" (config.h; HEAT_STATE) */
static flag_t at_limit;
static uint32_t at_limit_since;
static uint8_t at_limit_cand;
/* the heaters' total in averages of HEATER_AVG_S, the newest first in ring order, back to HEATER_READY2_S */
#define READY_RING (HEATER_READY2_S / HEATER_AVG_S + 1)
static float tot_avg[READY_RING], tot_sum;
static uint16_t tot_n;
static uint8_t tot_have, tot_i, ready_grade, steady1, steady2;
static uint32_t tot_start, zone_in_since, grade2_since;
static uint8_t grade2_on;
#ifdef BOOT0_STRAP
static uint32_t opt_ok_since;
static uint8_t opt_ok_valid, opt_refused;
static uint8_t scan_rails_ok;           /* the last ADC scan had +5V, +2V5_CML and +3V3 in range */
#endif

static const out_pin_t ff_en_pin[2] = { PIN_FF_EN_A, PIN_FF_EN_B };
static const out_pin_t band_v1_pin[2] = { PIN_BAND_A_V1, PIN_BAND_B_V1 };
static const out_pin_t band_v2_pin[2] = { PIN_BAND_A_V2, PIN_BAND_B_V2 };
/* BAND code (the row) -> each channel's first PE42540's (V1, V2): gen/bank.py BAND_CODE.  Table 5 has L L RF1, H L
 * RF2, L H RF3, H H RF4; channel A's rows A-D sit on RF1, RF3, RF4, RF2 of its incoming switch, and channel B, its
 * mirror image, on RF2, RF4, RF3, RF1.  (The outgoing switch takes V1 inverted, V2 the same: gen/sch_bands.py.)  The
 * pulls (PULL: A up, B down) give channel A row C and channel B row D.  test/test_band.c checks this table against
 * gen/bank.py through sim.c's model, and against its own copy of the brief's codes. */
static const struct { uint8_t v1, v2; } band_ctl[2][4] = {
    { [BAND_ROW_A] = { 0, 0 }, [BAND_ROW_B] = { 0, 1 }, [BAND_ROW_C] = { 1, 1 }, [BAND_ROW_D] = { 1, 0 } },   /* A */
    { [BAND_ROW_A] = { 1, 0 }, [BAND_ROW_B] = { 1, 1 }, [BAND_ROW_C] = { 0, 1 }, [BAND_ROW_D] = { 0, 0 } },   /* B */
};

/* drive the lines of the channels in `chans` (bit 0 A, bit 1 B) to their rows in `want` (BAND's layout): every V1
 * first, then every V2, BAND_EDGE_GAP_US later when `gap` (a channel moves both of its lines) */
static void band_lines(uint8_t chans, uint8_t want, int gap)
{
    for (int ch = 0; ch < 2; ch++)
        if (chans & (1u << ch))
            hw_pin_write(band_v1_pin[ch], band_ctl[ch][BAND_CODE(want, ch)].v1);
    if (gap)
        hw_delay_us(BAND_EDGE_GAP_US);
    for (int ch = 0; ch < 2; ch++)
        if (chans & (1u << ch))
            hw_pin_write(band_v2_pin[ch], band_ctl[ch][BAND_CODE(want, ch)].v2);
}

static void safe_outputs(void)
{
    hw_pin_write(PIN_FF_EN_A, 0);
    hw_pin_write(PIN_FF_EN_B, 0);
    hw_refbuf_sel(REFBUF_HIZ);
    for (int k = 0; k < HEATER_N; k++)
        hw_heater_pwm(k, 0);
}

static void led(out_pin_t pin, int on) { hw_pin_write(pin, LED_LEVEL(on)); }

static int16_t cal16(unsigned off) { const uint8_t *c = regs_cal(); return (int16_t)(c[off] | (c[off + 1] << 8)); }

static int setpoint_ok(int16_t c100) { return c100 >= SETPOINT_MIN_C100 && c100 <= SETPOINT_MAX_C100; }

static void settle_restart(uint32_t now)
{
    tot_have = tot_i = ready_grade = steady1 = steady2 = 0;
    tot_sum = 0.0f;
    tot_n = 0;
    tot_start = zone_in_since = grade2_since = now;
    grade2_on = 0;
}

static void apply_cal(void)
{
    for (int k = 0; k < 4; k++)
        tmp117_set_offset(k, cal16(CAL_TEMP_OFFSET(k)));
}

static void load_cal(void)
{
    uint8_t buf[CAL_LEN];
    if (hw_cal_load(buf, CAL_LEN) == 0 && (buf[CAL_MAGIC_OFF] | (buf[CAL_MAGIC_OFF + 1] << 8)) == CAL_MAGIC &&
        crc16_ccitt(buf, CAL_CRC_OFF) == (uint16_t)((buf[CAL_CRC_OFF] << 8) | buf[CAL_CRC_OFF + 1])) {
        regs_cal_load(buf);
    } else {
        faults |= FAULT_CAL;
    }
    apply_cal();
}

static void save_cal(void)
{
    uint8_t buf[CAL_LEN];
    memcpy(buf, regs_cal(), CAL_LEN);
    buf[CAL_MAGIC_OFF] = (uint8_t)CAL_MAGIC;
    buf[CAL_MAGIC_OFF + 1] = (uint8_t)(CAL_MAGIC >> 8);
    uint16_t crc = crc16_ccitt(buf, CAL_CRC_OFF);
    buf[CAL_CRC_OFF] = (uint8_t)(crc >> 8);
    buf[CAL_CRC_OFF + 1] = (uint8_t)crc;
    regs_cal_load(buf);
    if (hw_cal_save(buf, CAL_LEN) == 0)
        faults &= (uint16_t)~FAULT_CAL;
}

void app_init(void)
{
    memset(&v, 0, sizeof v);
    safe_outputs();
    /* each channel's row as its pulls hold it (A row C, B row D), muted.  After a reset the lines already rest
     * there (hw_init drives the pulls' levels), so nothing moves; if they did not, the gap keeps the PE42540's
     * switching rate */
    band_lines(3, BAND_DEFAULT, 1);         /* (the output gate stays shut far longer than BAND_SETTLE_US: the PLL first) */
    band_now = BAND_DEFAULT;
    v.band = band_now;
    hw_pin_write(PIN_PLL_CE, 0);
    hw_pin_write(PIN_PLL_SYNC, 0);
    hw_pin_write(PIN_PLL_SYSREFREQ, 0);
    hw_pin_write(PIN_ATTA_LE, 0);
    hw_pin_write(PIN_ATTB_LE, 0);
    led(PIN_LED_LOCK, 0);
    led(PIN_LED_HEAT, 0);
#ifdef HEAT_ARM_PIN
    hw_pin_write(PIN_HEAT_ARM, 0);                  /* not armed: THERM_N low, every heater's gate shut */
    heat_armed = 0;
#endif
#ifdef WDT_EN_PIN
    hw_pin_write(PIN_WDT_EN, 0);                    /* the FPGA's watchdog off until CONTROL[13] (outputs()) */
#endif
    hw_pin_write(PIN_REF_FILTA, 1);                 /* the pull-up's state: with FILTB strapped high, 50 MHz */
    hw_spi_enable(0);
    regs_init();
    host_slave_init();
    sb_init();
    pll_init();
    tmp117_init();
    heater_init();
    have_tm = 0;
    cc_cand = CC_NONE;
    cc_count = 0;
    drone_count = 0;
    usb_cap_mw = 0.0f;
    usb_cap_ms = hw_millis();
    fuse_cap_mw = (float)HEATER_MAX_MW_LIMIT;
    fuse_cap_ms = hw_millis();
    source_cap_mw = cap_mw = 0;                     /* the source is not known yet: no heat until it is */
    rail_bad_scans = rail_good_scans = 0;
    adc_rail_bad = v5_ok = v5_settled = v5_in_valid = 0;
    pll_rail_ok = rf_rail_ok = rf_was_ok = 0;
    memset(rail_flag, 0, sizeof rail_flag);
    gnss_bad = (flag_t){ 0, 0 };
    monitor_init();
    sensors_init();
    atten_pending = 3;
    last_losses = 0;
    overtemp_clear_valid = 0;
    warmup_start = hw_millis();
    warmup_done = 0;
    zone_was_ok = zone_out = 0;
    memset(heater_fault_timing, 0, sizeof heater_fault_timing);
    faults = 0;
    last_step_ms = hw_millis();
    ref_from_host = 0;
    gain_pct = 100;
    at_limit = (flag_t){ 0, 0 };
    at_limit_cand = 0;
    wdt_test = identifying = 0;
    stuck_mask = 0;
    memset(stuck_timing, 0, sizeof stuck_timing);
#ifdef HEAT_SUPPLY_GATED
    heat_supply_up = heat_supply_cand = 0;
    heat_supply_since = hw_millis();
#endif
    at_limit_since = hw_millis();
    settle_restart(hw_millis());
#ifdef BOOT0_STRAP
    opt_ok_valid = opt_refused = scan_rails_ok = 0;
#endif
    load_cal();
    /* what the CAL block stores for power-up: the heaters' start (off unless the flag is set: regs.h CONTROL_DEFAULT)
     * and the set point */
    if ((uint16_t)cal16(CAL_HEAT_AUTO) == CAL_HEAT_AUTO_ON)
        regs_set16(REG_CONTROL, CONTROL_RUN);
    if ((uint16_t)cal16(CAL_WDT_ARM) == CAL_WDT_ARM_ON)
        regs_set16(REG_CONTROL, (uint16_t)(regs_get16(REG_CONTROL) | CTL_WDT_EN));
    if (setpoint_ok(cal16(CAL_SETPOINT)))
        regs_set16(REG_SETPOINT, (uint16_t)cal16(CAL_SETPOINT));
    {
        /* a stored lab reference (CAL_REF_MHZ) is tried first; autodetect still runs */
        uint32_t ref = (uint32_t)(uint16_t)cal16(CAL_REF_MHZ) * 1000000u;
        if (pll_has_plan(ref))
            pll_request(ref, 1);
    }
    heaters_were_on = (uint8_t)((regs_get16(REG_CONTROL) & CTL_HEATERS_ON) != 0);   /* the warm-up runs from here */
    regs_set16(REG_RESET_CAUSE, hw_reset_cause());
    v.i2c_addr = HOST_I2C_ADDR;
    hw_host_slave_enable(HOST_I2C_ADDR);            /* a fixed address: no R_GA on this board */
}

static int in(uint32_t x, uint32_t lo, uint32_t hi) { return x >= lo && x <= hi; }

/* ---- rails: the ADC (fast) and the INA3221s and INA226 (accurate, and the only view of the other rails) ---------- */

/* RAIL[0..5]: each slot from its INA3221 channel while that chip answers, else from the ADC where it has one
 * (+5V, +2V5_CML, +3V3), else 0 (+3V3_PLL, +3V3_RF).  Slot 5 was the pod's VIO: reserved, 0 */
static void publish_rails(void)
{
    static const int8_t mon_of[RAIL_SLOTS] = { MRAIL_5V, MRAIL_3V3_PLL, MRAIL_3V3_RF, MRAIL_2V5_CML, MRAIL_3V3, -1 };
    const uint32_t *r = v.tm.rail_mv;
    uint32_t val[RAIL_SLOTS] = { r[RAIL_5V], 0, 0, r[RAIL_2V5_CML], r[RAIL_3V3], 0 };
    if (!have_tm)
        val[0] = val[3] = val[4] = 0;
    for (int k = 0; k < RAIL_SLOTS; k++) {
        if (mon_of[k] >= 0 && monitor_rail_valid(mon_of[k])) {
            int32_t mv = monitor_rail_mv(mon_of[k]);
            val[k] = mv < 0 ? 0u : (uint32_t)mv;
        }
        regs_set16((uint16_t)(REG_RAIL + 2 * k), (uint16_t)(val[k] > 65535 ? 65535 : val[k]));
    }
}

static void hold(flag_t *f, int cond)
{
    if (cond == f->on) {
        f->n = 0;
    } else if (++f->n >= MON_BAD_CYCLES) {
        f->on = (uint8_t)cond;
        f->n = 0;
    }
}

static uint16_t na_or(int valid, int32_t x)
{
    if (!valid)
        return MON_NA;
    return (uint16_t)(int16_t)(x > 32767 ? 32767 : (x < -32767 ? -32767 : x));
}

static int32_t clamp_mw(int32_t p) { return p < 0 ? 0 : (p > 32767 ? 32767 : p); }

/* ---- the power source, and the heaters' cap ---------------------------------------------------------------------- */

/* the cap in effect: the host's HEATER_MAX_MW and what the source allows, the lower; applied to the heater outputs at
 * once when it falls below what they are making (not at the next TMP117 cycle, and past the loops' rate limit) */
static void heater_outputs(void);
static void apply_cap(void)
{
    uint16_t host = regs_get16(REG_HEATER_MAX_MW);
    cap_mw = host < source_cap_mw ? host : source_cap_mw;
    regs_set16(REG_HEATER_CAP_MW, cap_mw);
    regs_set16(REG_SOURCE_CAP_MW, source_cap_mw);
    if (heater_limit((float)cap_mw))
        heater_outputs();
}

/* on the drone: F1301's input-current cap, and with USB attached too the live cap that keeps the drone-loss step
 * USB-safe, (USB_I_LIMIT_MA - +5V's current) x USB_ATTACHED_V_MV (config.h) */
static void set_source_cap(void)
{
    if (v.source == SRC_DRONE) {
        float cap = fuse_cap_mw;
        if (v.cc_class != CC_NONE) {
            float u = (float)heater_usb_attached_cap_mw(monitor_rail_ma(MRAIL_5V), monitor_rail_valid(MRAIL_5V));
            if (u < cap)
                cap = u;
        }
        source_cap_mw = (uint16_t)(cap + 0.5f);
    } else if (v.source == SRC_USB && v.cc_class == CC_3A0) {
        source_cap_mw = (uint16_t)(usb_cap_mw + 0.5f);
    } else {
        source_cap_mw = 0;
    }
    apply_cap();
}

/* drone or USB, from this cycle's readings (config.h): into "drone" after MON_BAD_CYCLES readings, out of it on one */
static void power_source(void)
{
    int drone_now = 0;
    if (monitor_rail_valid(MRAIL_VIN))
        drone_now = monitor_rail_mv(MRAIL_VIN) > SRC_DRONE_MIN_MV;
    else if (monitor_rail_valid(MRAIL_5V_BUCK))
        drone_now = monitor_rail_mv(MRAIL_5V_BUCK) > SRC_BUCK_ON_MV;     /* the INA226 missing: the buck runs only then */
    uint8_t was = v.source;
    if (drone_now) {
        if (v.source == SRC_UNKNOWN || ++drone_count >= MON_BAD_CYCLES)
            v.source = SRC_DRONE;                   /* the first reading after boot decides at once */
    } else {
        v.source = SRC_USB;
    }
    if (v.source != SRC_USB || !drone_now)
        drone_count = 0;
    if (v.source == SRC_USB && was != SRC_USB) {
        usb_cap_mw = 0.0f;                          /* onto USB: start from nothing (config.h) */
        usb_cap_ms = hw_millis();
    }
    if (v.source == SRC_DRONE && was != SRC_DRONE) {
        fuse_cap_mw = (float)HEATER_MAX_MW_LIMIT;   /* onto the drone: F1301's cap starts open (config.h "F1301") */
        fuse_cap_ms = hw_millis();
    }
}

/* the USB limiter (config.h), once a telemetry cycle: VBUS's current at or below USB_I_LIMIT_MA, aimed at the middle of
 * its hysteresis band */
static void usb_limiter(uint32_t now)
{
    uint32_t dt = now - usb_cap_ms;
    usb_cap_ms = now;
    if (v.source != SRC_USB || v.cc_class != CC_3A0 || !monitor_rail_valid(MRAIL_VBUS)) {
        usb_cap_mw = 0.0f;                          /* no room, or no way to see VBUS: no heat on USB */
        return;
    }
    float i_ma = (float)monitor_rail_ma(MRAIL_VBUS), v_mv = (float)monitor_rail_mv(MRAIL_VBUS);
    float target = heater_total_mw() + ((float)USB_I_TARGET_MA - i_ma) * v_mv / 1000.0f;
    if (target < 0.0f)
        target = 0.0f;
    if (target > (float)HEATER_MAX_MW_LIMIT)
        target = (float)HEATER_MAX_MW_LIMIT;
    if (i_ma > (float)USB_I_LIMIT_MA) {
        if (target < usb_cap_mw)
            usb_cap_mw = target;                    /* over: down to the target at once */
    } else if (i_ma < (float)(USB_I_LIMIT_MA - USB_I_HYST_MA) && target > usb_cap_mw) {
        float a = (float)dt / (float)(USB_RISE_TAU_MS + dt);   /* under: up towards it, about USB_RISE_TAU_MS */
        usb_cap_mw += (target - usb_cap_mw) * a;
    }                                               /* between: hold */
}

/* F1301's input-current cap (config.h "F1301"), once a telemetry cycle on the drone's power: the drone current (U1302)
 * at or below FUSE_IN_PCT % of the fuse's derated rating at U1413's temperature, aimed at the middle of the band under
 * it; without U1302, the fixed estimate from +5V_BUCK's power */
static void fuse_limiter(uint32_t now)
{
    uint32_t dt = now - fuse_cap_ms;
    fuse_cap_ms = now;
    if (v.source != SRC_DRONE) {
        fuse_cap_mw = (float)HEATER_MAX_MW_LIMIT;   /* F1301 carries nothing */
        return;
    }
    int16_t t = 0;
    int t_ok = sensors_tmpx_c100(FUSE_IN_TMPX_K, &t);
    uint32_t i_lim = heater_fuse_in_limit_ma(t, t_ok);
    if (!monitor_rail_valid(MRAIL_VIN)) {
        int32_t pb = monitor_rail_valid(MRAIL_5V_BUCK)
                     ? (monitor_rail_mv(MRAIL_5V_BUCK) * monitor_rail_ma(MRAIL_5V_BUCK) + 500) / 1000 : 0;
        fuse_cap_mw = heater_fuse_in_fallback_mw(i_lim, pb);
        return;
    }
    float i_ma = (float)monitor_rail_ma(MRAIL_VIN);
    float target = heater_fuse_in_target_mw(heater_total_mw(), i_lim, monitor_rail_ma(MRAIL_VIN),
                                            (uint32_t)monitor_rail_mv(MRAIL_VIN));
    if (i_ma > (float)i_lim) {
        if (target < fuse_cap_mw)
            fuse_cap_mw = target;                   /* over: down to the target at once */
    } else if (i_ma < (float)i_lim - (float)FUSE_IN_HYST_MA && target > fuse_cap_mw) {
        float a = (float)dt / (float)(USB_RISE_TAU_MS + dt);   /* under: up towards it */
        fuse_cap_mw += (target - fuse_cap_mw) * a;
    }                                               /* between: hold */
}

/* each rail's limits, and whether it is checked now: VIN and +5V_BUCK only on the drone's power, VBUS only while a
 * USB-C source is attached */
static int rail_limits(int r, int32_t *lo, int32_t *hi)
{
    static const struct { int16_t lo, hi; } lim[MRAIL_N] = {
        [MRAIL_5V] = { RAIL_5V_MIN, RAIL_5V_MAX }, [MRAIL_3V3_PLL] = { RAIL_3V3_MIN, RAIL_3V3_MAX },
        [MRAIL_3V3_RF] = { RAIL_3V3_MIN, RAIL_3V3_MAX }, [MRAIL_2V5_CML] = { RAIL_2V5_MIN, RAIL_2V5_MAX },
        [MRAIL_3V3] = { RAIL_3V3_MIN, RAIL_3V3_MAX }, [MRAIL_VIN] = { 0, 0 },
        [MRAIL_VBUS] = { RAIL_VBUS_MIN, RAIL_VBUS_MAX }, [MRAIL_1V2] = { RAIL_1V2_MIN, RAIL_1V2_MAX },
        [MRAIL_VCCA] = { RAIL_VCCA_MIN, RAIL_VCCA_MAX }, [MRAIL_2V5] = { RAIL_2V5_MIN, RAIL_2V5_MAX },
        [MRAIL_5V_BUCK] = { RAIL_5V_BUCK_MIN, RAIL_5V_BUCK_MAX }, [MRAIL_3V3_DLY] = { RAIL_3V3_MIN, RAIL_3V3_MAX },
        [MRAIL_2V5_SMP] = { RAIL_2V5_MIN, RAIL_2V5_MAX }, [MRAIL_5V_HEAT] = { RAIL_5V_HEAT_MIN, RAIL_5V_HEAT_MAX },
    };
    if (r == MRAIL_VIN) {                           /* beyond int16 */
        *lo = RAIL_VIN_MIN;
        *hi = RAIL_VIN_MAX;
    } else {
        *lo = lim[r].lo;
        *hi = lim[r].hi;
    }
    if (r == MRAIL_VIN || r == MRAIL_5V_BUCK)
        return v.source == SRC_DRONE;
    if (r == MRAIL_VBUS)
        return v.cc_class != CC_NONE;
#ifdef HEAT_SUPPLY_GATED
    if (r == MRAIL_5V_HEAT)
        return heat_supply_up;                      /* rp16: no +5V_HEAT while THERM_N is low (config.h) */
#endif
    return 1;
}

/* after each telemetry cycle (monitor.c, every MON_PERIOD_MS) */
static void monitor_cycle(uint32_t now)
{
    power_source();
    uint16_t rb = 0;
    for (int r = 0; r < MRAIL_N; r++) {
        int32_t lo, hi;
        int checked = rail_limits(r, &lo, &hi);
        int valid = monitor_rail_valid(r);
        int32_t mv = monitor_rail_mv(r);
        hold(&rail_flag[r], checked && valid && (mv < lo || mv > hi));
        if (rail_flag[r].on)
            rb |= (uint16_t)RB_RAIL(r);
        uint16_t mv_reg = na_or(valid, mv), ma_reg = na_or(valid, monitor_rail_ma(r));
        if (r < MRAIL_VIN) {
            regs_set16((uint16_t)(REG_RAIL_MA + 2 * r), ma_reg);
        } else {
            regs_set16((uint16_t)(REG_RAILX_MV + 2 * (r - MRAIL_VIN)), mv_reg);
            regs_set16((uint16_t)(REG_RAILX_MA + 2 * (r - MRAIL_VIN)), ma_reg);
        }
    }
    v.mon_rail_bad = rb != 0;
    /* +2V8_GNSS: GNSS_EN (the FPGA's) switches it and the pMCU cannot see it, so 0 V at 0 mA is "off".  Bad only while
     * the LNAs draw current and the rail is out of range (a sagging LDO, a short, a wrong part).  A switch-on or -off
     * inside one 106 ms average shows on one cycle at most; the hold needs two. */
    int gv = monitor_gnss_valid();
    int32_t gmv = monitor_gnss_mv(), gma = monitor_gnss_ma();
    hold(&gnss_bad, gv && gma > GNSS_ON_MA && (gmv < GNSS_RAIL_MIN_MV || gmv > GNSS_RAIL_MAX_MV));
    if (gnss_bad.on)
        rb |= RB_GNSS;
    v.rail_bad_bits = rb;
    regs_set16(REG_GNSS_MV, na_or(gv, gmv));
    regs_set16(REG_GNSS_MA, na_or(gv, gma));
    /* the board's input power: the drone's and USB's */
    int pin = monitor_rail_valid(MRAIL_VIN), pus = monitor_rail_valid(MRAIL_VBUS);
    int32_t p = 0;
    if (pin)
        p += (monitor_rail_mv(MRAIL_VIN) * monitor_rail_ma(MRAIL_VIN) + 500) / 1000;
    if (pus)
        p += (monitor_rail_mv(MRAIL_VBUS) * monitor_rail_ma(MRAIL_VBUS) + 500) / 1000;
    regs_set16(REG_POWER_IN_MW, (pin || pus) ? (uint16_t)clamp_mw(p) : MON_NA);
    /* the heaters' measured power: +5V_HEAT, V x I (the commands are HEATER_MW) */
    int hv = monitor_rail_valid(MRAIL_5V_HEAT);
    int32_t hp = (monitor_rail_mv(MRAIL_5V_HEAT) * monitor_rail_ma(MRAIL_5V_HEAT) + 500) / 1000;
    regs_set16(REG_HEAT_PWR_MW, hv ? (uint16_t)clamp_mw(hp) : MON_NA);
    for (int k = 0; k < MON_NTEMP; k++)
        regs_set16((uint16_t)(REG_TEMP_X + 2 * k), na_or(monitor_temp_valid(k), monitor_temp_c100(k)));
    uint16_t f2 = 0;
    for (int k = 0; k < MON_NDEV; k++) {
        int bad = monitor_fault(k);
        if (k <= MON_U513) {
            if (bad)
                faults |= (uint16_t)FAULT_MON(k);
            else
                faults &= (uint16_t)~FAULT_MON(k);
        } else if (bad) {
            f2 |= (uint16_t)(k == MON_U1309 ? FAULT2_U1309 : k == MON_U1310 ? FAULT2_U1310 :
                             k == MON_U1302 ? FAULT2_U1302 : k == MON_U1420 ? FAULT2_U1420 : FAULT2_U1312);
        }
    }
    v.faults2 = f2;
    publish_rails();
    usb_limiter(now);
    fuse_limiter(now);
    set_source_cap();
}

/* +3V3_PLL and +3V3_RF up: U410's readings while it answers (the rail-good gating before the monitors went to loop 4),
 * else +5V, the LDOs' input, in range for LDO_SETTLE_MS.  Either way the ADC's +5V scan (every 5 ms) drops them at
 * once.  A U410 reading counts only if it was taken MON_INA_FRESH_MS after +5V came (back) into range: one from
 * before, or an average that spans the dip, would vouch for a rail still in its soft start.  U410 is read every
 * MON_PERIOD_MS, so one LDO failing alone is caught within about one cycle. */
static void rail_gates(void)
{
    int u410 = monitor_ok(MON_U410);
    int fresh = v5_in_valid && (int32_t)(monitor_read_ms(MON_U410) - (v5_in_since + MON_INA_FRESH_MS)) >= 0;
    pll_rail_ok = (uint8_t)(v5_ok && (u410 ? fresh && in((uint32_t)monitor_rail_mv(MRAIL_3V3_PLL), RAIL_3V3_MIN,
                                                         RAIL_3V3_MAX)
                                           : v5_settled));
    rf_rail_ok = (uint8_t)(v5_ok && (u410 ? fresh && in((uint32_t)monitor_rail_mv(MRAIL_3V3_RF), RAIL_3V3_MIN,
                                                        RAIL_3V3_MAX)
                                          : v5_settled));
    v.pll_rail_ok = pll_rail_ok;
    v.rf_rail_ok = rf_rail_ok;
}

/* ---- ADC scan: USB-C, rails, telemetry ------------------------------------------------------------------------- */

static uint8_t cc_classify(uint32_t mv)
{
    if (mv < CC_ATTACH_MV)
        return CC_NONE;
    if (mv < CC_DEFAULT_MAX_MV)
        return CC_DEFAULT;
    if (mv < CC_1A5_MAX_MV)
        return CC_1A5;
    return CC_3A0;
}

/* the USB-C source's advertisement, from the higher CC line, held CC_STABLE_READS of U1204's readings before it is
 * believed (`got`: sensors_cc_take()'s 1, a reading, or 2, none: U1204 did not answer, or is missing or failed, which
 * counts as 0 V on both lines and so as no source).  A class that drops while the board runs on USB alone cuts the
 * heaters at once (the Type-C sink has 60 ms, tSinkAdj; U1204 is read every SENS_CC_PERIOD_MS) */
static void usb_cc(int got, const uint32_t mv[2])
{
    uint32_t c1 = mv[0], c2 = mv[1];
    v.cc_mv[0] = c1;
    v.cc_mv[1] = c2;
    v.cc_valid = (uint8_t)(got == 1);
    uint8_t cls = cc_classify(c1 > c2 ? c1 : c2);
    if (cls != cc_cand) {
        cc_cand = cls;
        cc_count = 1;
    } else if (cc_count < CC_STABLE_READS) {
        cc_count++;
    }
    if (cc_count >= CC_STABLE_READS && cls != v.cc_class) {
        v.cc_class = cls;
        if (cls != CC_3A0)
            usb_cap_mw = 0.0f;
        set_source_cap();
    }
    v.cc_on_cc2 = (uint8_t)(c2 > c1);
    regs_set16(REG_USB_CC, (uint16_t)(v.cc_class | (v.cc_class != CC_NONE && v.cc_on_cc2 ? 4u : 0u)));
    regs_set16(REG_CC_MV, got == 1 ? (uint16_t)(c1 > 32767 ? 32767 : c1) : MON_NA);   /* 8000h: U1204 unread */
    regs_set16(REG_CC_MV + 2, got == 1 ? (uint16_t)(c2 > 32767 ? 32767 : c2) : MON_NA);
}

static void on_scan(uint32_t now)
{
    telem_convert(codes, hw_vrefint_cal(), regs_cal(), &v.tm);
    have_tm = 1;
    sensors_ext_mv(1, (int32_t)v.tm.ftune_mv);   /* ADC_MV[3] (0x4216): FTUNE, from PA6 since 2026-11-27 */

    const uint32_t *r = v.tm.rail_mv;
    v5_ok = (uint8_t)in(r[RAIL_5V], RAIL_5V_MIN, RAIL_5V_MAX);
    if (!v5_ok) {
        v5_in_valid = 0;
        v5_settled = 0;                         /* at once: the LMX2572's logic pins must not outlive its rail */
    } else if (!v5_in_valid) {
        v5_in_valid = 1;
        v5_in_since = now;
    } else if (now - v5_in_since >= LDO_SETTLE_MS) {
        v5_settled = 1;
    }
    int all_ok = v5_ok && in(r[RAIL_2V5_CML], RAIL_2V5_MIN, RAIL_2V5_MAX) && in(r[RAIL_3V3], RAIL_3V3_MIN, RAIL_3V3_MAX);
#ifdef BOOT0_STRAP
    scan_rails_ok = (uint8_t)all_ok;
#endif
    if (all_ok) {
        rail_bad_scans = 0;
        if (++rail_good_scans >= RAIL_BAD_SCANS) {
            rail_good_scans = RAIL_BAD_SCANS;
            adc_rail_bad = 0;
        }
    } else {
        rail_good_scans = 0;
        if (++rail_bad_scans >= RAIL_BAD_SCANS) {
            rail_bad_scans = RAIL_BAD_SCANS;
            adc_rail_bad = 1;
        }
    }

    publish_rails();
    regs_set16(REG_DET_A, (uint16_t)v.tm.det_cdbm[0]);
    regs_set16(REG_DET_B, (uint16_t)v.tm.det_cdbm[1]);
    for (int k = 0; k < HEATER_N; k++)
        regs_set16(REG_HEATER_MA_K(k), (uint16_t)v.tm.heat_ma[k]);
    v.adc_rail_bad = adc_rail_bad;
}

/* ---- heaters --------------------------------------------------------------------------------------------------- */
static uint32_t group_fs_ma(int k)
{
    /* full-scale current scales with VDD (the PWM's high level) */
    uint32_t fs = (uint16_t)cal16(CAL_HEATER_FS_MA(k));
    if (fs == 0 || fs > 1000)
        fs = HEATER_FS_MA_AT_3V3;
    return have_tm ? fs * v.tm.vdda_mv / 3300u : fs;
}

/* the heaters' supply, for their commands' mW to mA and each group's maximum: +5V_HEAT (INA226 0x46) while it answers,
 * else +5V (the ADC's: the two come from the same sources through two TPS2121s), else 5 V */
static uint32_t v5_mv(void)
{
    if (monitor_rail_valid(MRAIL_5V_HEAT) && monitor_rail_mv(MRAIL_5V_HEAT) > 1000)
        return (uint32_t)monitor_rail_mv(MRAIL_5V_HEAT);
    return (have_tm && v.tm.rail_mv[RAIL_5V] > 1000) ? v.tm.rail_mv[RAIL_5V] : 5000u;
}

static void heater_outputs(void)
{
    for (int k = 0; k < HEATER_N; k++) {
        float ma = heater_mw(k) * 1000.0f / (float)v5_mv();
        uint32_t fs = group_fs_ma(k);
        uint32_t duty = fs ? (uint32_t)(ma * (float)HEATER_PWM_TOP / (float)fs + 0.5f) : 0;
        if (duty > HEATER_PWM_TOP)
            duty = HEATER_PWM_TOP;
        hw_heater_pwm(k, (uint16_t)duty);
        regs_set16((uint16_t)(REG_HEATER_MW + 2 * k), (uint16_t)(heater_mw(k) + 0.5f));
    }
}

static void temperature_cycle(uint32_t now)
{
    int16_t sp = (int16_t)regs_get16(REG_SETPOINT);
    int heaters_on = (regs_get16(REG_CONTROL) & CTL_HEATERS_ON) != 0;
    int any_over = 0, all_below = 1;

    for (int k = 0; k < TMP117_N; k++) {
        regs_set16((uint16_t)(REG_TEMP + 2 * k), (uint16_t)tmp117_c100(k));
        if (tmp117_failed(k))
            faults |= (uint16_t)FAULT_SENSOR(k);
        else
            faults &= (uint16_t)~FAULT_SENSOR(k);
        if (tmp117_valid(k)) {
            if (tmp117_c100(k) > HEATER_OVERTEMP_C100)
                any_over = 1;
            if (tmp117_c100(k) >= HEATER_OVERTEMP_CLEAR_C100)
                all_below = 0;
        }
    }
    if (any_over) {
        v.overtemp = 1;
        overtemp_clear_valid = 0;
    } else if (v.overtemp) {
        if (!all_below) {
            overtemp_clear_valid = 0;
        } else if (!overtemp_clear_valid) {
            overtemp_clear_valid = 1;
            overtemp_clear_since = now;
        } else if (now - overtemp_clear_since >= HEATER_OVERTEMP_CLEAR_MS) {
            v.overtemp = 0;
        }
    }

    /* warm-up: from heaters-on until every loop's sensor has come within the band below the set point once */
    if (heaters_on && !heaters_were_on) {
        warmup_start = now;
        warmup_done = 0;
        settle_restart(now);
        for (int k = 0; k < HEATER_N; k++) {        /* a fresh start clears the heater faults */
            faults &= (uint16_t)~FAULT_HEATER(k);
            heater_fault_timing[k] = 0;
        }
    }
    heaters_were_on = (uint8_t)heaters_on;
    if (heaters_on && !warmup_done) {
        int warm = 1;
        for (int k = 0; k < HEATER_N; k++)
            if (!tmp117_valid(k) || tmp117_c100(k) < sp - HEATER_ZONE_BAND_C100)
                warm = 0;
        if (warm || now - warmup_start >= (uint32_t)HEATER_WARMUP_TIMEOUT_S * 1000u)
            warmup_done = 1;
    }
    v.warmup = (uint8_t)(heaters_on && !warmup_done);

    /* zone at set point, and excursions from it */
    int ok = 1;
    for (int k = 0; k < HEATER_N; k++) {
        int d = tmp117_c100(k) - sp;
        if (!tmp117_valid(k) || d > HEATER_ZONE_BAND_C100 || d < -HEATER_ZONE_BAND_C100)
            ok = 0;
    }
    if (ok) {
        zone_out = 0;
        v.zone_ok = 1;
        zone_was_ok = 1;
    } else if (++zone_out >= HEATER_ZONE_OUT_SAMPLES) {
        zone_out = HEATER_ZONE_OUT_SAMPLES;
        if (zone_was_ok && v.zone_ok)
            v.alert_latch |= AL_ZONE;
        v.zone_ok = 0;
    }

    /* the control step */
    heater_in_t hin;
    uint32_t v5 = v5_mv();
    uint32_t dt = now - last_step_ms;
    last_step_ms = now;
    hin.setpoint_c100 = sp;
    hin.total_max_mw = cap_mw;                      /* HEATER_MAX_MW and the power source's, the lower */
    hin.gain_pct = gain_pct;
    hin.dt_s = (dt > 2000 ? 2000 : dt) / 1000.0f;
    for (int k = 0; k < HEATER_N; k++) {
        uint32_t ima = group_fs_ma(k);
        if (ima > HEATER_GROUP_MAX_MA)
            ima = HEATER_GROUP_MAX_MA;              /* the design current, whatever the full scale and the supply */
        uint32_t gmax = ima * v5 / 1000u;
        hin.group_max_mw[k] = (uint16_t)(gmax > HEATER_GROUP_MAX_MW ? HEATER_GROUP_MAX_MW : gmax);
        hin.t_c100[k] = tmp117_c100(k);
        /* THERM_N low: the hardware has cut the heaters; holding the loops off too keeps their integrators from
         * winding up against a heater that is not heating */
        hin.run[k] = (uint8_t)(heaters_on && heat_armed && !stuck_mask && !v.overtemp && !v.therm && tmp117_valid(k) &&
                               !(faults & FAULT_HEATER(k)));
    }
    heater_step(&hin);
    heater_outputs();

    /* a loop at its floor or its limit, or the total at the cap (config.h): held HEATER_LIMIT_HOLD_MS either way */
    int lim = 0;
    float total = heater_total_mw();
    for (int k = 0; k < HEATER_N; k++)
        if (hin.run[k] && (heater_mw(k) < (float)HEATER_FLOOR_MW ||
                           heater_mw(k) * 100.0f > (float)hin.group_max_mw[k] * (float)HEATER_LIMIT_PCT))
            lim = 1;
    if (heaters_on && total * 100.0f > (float)cap_mw * (float)HEATER_LIMIT_PCT)
        lim = 1;
    if (!heaters_on)
        lim = 0;
    if (lim != at_limit_cand) {
        at_limit_cand = (uint8_t)lim;
        at_limit_since = now;
    }
    if (lim == at_limit.on) {
        at_limit_since = now;
    } else if (now - at_limit_since >= HEATER_LIMIT_HOLD_MS) {
        at_limit.on = (uint8_t)lim;
        at_limit_since = now;
    }
    /* ready to map: the total, in averages of HEATER_AVG_S, now against HEATER_READY_S (and HEATER_READY2_S) ago */
    if (!v.zone_ok)
        zone_in_since = now;
    tot_sum += total;
    tot_n++;
    if (now - tot_start >= (uint32_t)HEATER_AVG_S * 1000u) {
        tot_i = (uint8_t)((tot_i + 1) % READY_RING);
        tot_avg[tot_i] = tot_sum / (float)tot_n;
        tot_sum = 0.0f;
        tot_n = 0;
        tot_start = now;
        if (tot_have < READY_RING)
            tot_have++;
        float d1 = tot_avg[tot_i] - tot_avg[(tot_i + READY_RING - HEATER_READY_S / HEATER_AVG_S) % READY_RING];
        float d2 = tot_avg[tot_i] - tot_avg[(tot_i + 1) % READY_RING];    /* the oldest: HEATER_READY2_S back */
        steady1 = (uint8_t)(tot_have > HEATER_READY_S / HEATER_AVG_S && d1 < (float)HEATER_READY_MW &&
                            d1 > -(float)HEATER_READY_MW);
        uint8_t s2 = (uint8_t)(tot_have >= READY_RING && d2 < (float)HEATER_READY2_MW && d2 > -(float)HEATER_READY2_MW);
        steady2 = s2;
    }
    uint32_t in_band = now - zone_in_since;
    uint8_t grade = 0;
    uint8_t base = (uint8_t)(heaters_on && warmup_done && v.zone_ok && !at_limit.on);
    if (base && steady1 && in_band >= (uint32_t)HEATER_READY_S * 1000u)
        grade = 1;
    /* grade 2: the 3 x 10^-4 window; grade 3: grade 2 itself held HEATER_READY2_S more (T2's definition) */
    uint8_t g2 = (uint8_t)(base && steady2 && in_band >= (uint32_t)HEATER_READY2_S * 1000u);
    if (g2 && !grade2_on)
        grade2_since = now;
    grade2_on = g2;
    if (g2) {
        grade = 2;
        if (now - grade2_since >= (uint32_t)HEATER_READY2_S * 1000u)
            grade = 3;
    }
    ready_grade = grade;
}

/* ---- the heater arm line (config.h) ---------------------------------------------------------------------------- */
#ifdef HEAT_ARM_PIN
static void arm_poll(void)
{
    if (heat_armed || stuck_mask || wdt_test || !tmp117_ee_done())
        return;                                     /* armed until the next reset; tripped; or the check still runs */
    int good = 0, bad = 0;
    for (int k = 0; k < TMP117_N; k++) {
        int r = tmp117_ee_result(k);
        if (r == TMP117_EE_OK || r == TMP117_EE_PROGRAMMED)
            good++;
        else if (r != TMP117_EE_ABSENT)
            bad++;
    }
    if ((good && !bad) || (regs_get16(REG_CONTROL) & CTL_ARM_FORCE)) {
        hw_pin_write(PIN_HEAT_ARM, 1);
        heat_armed = 1;
        faults &= (uint16_t)~FAULT_NOT_ARMED;
    } else {
        faults |= FAULT_NOT_ARMED;
    }
}
#endif

/* ---- the boot strap's option bit (config.h "the boot strap") ---------------------------------------------------- */
#ifdef BOOT0_STRAP
static void boot_strap(uint32_t now)
{
    uint32_t o = hw_boot_opt();
    uint16_t state;
    if (!(o & HW_OPT_NBOOT_SEL)) {
        state = (o & HW_OPT_TRIED) ? BOOT_OPT_DONE : BOOT_OPT_READY;
    } else if (o & HW_OPT_TRIED) {
        state = BOOT_OPT_FAILED;
    } else if ((o & HW_OPT_VERR) || !(o & HW_OPT_NBOOT1) || opt_refused) {
        state = BOOT_OPT_REFUSED;
    } else {
        state = BOOT_OPT_WAITING;
        int ok = have_tm && scan_rails_ok && !adc_rail_bad && v.source != SRC_UNKNOWN &&
                 !(regs_get16(REG_CONTROL) & CTL_OUTPUT_EN) && !hw_tx_en();
        if (o & HW_OPT_BOOT0_PIN) {
            /* the pin high now: with the bit cleared, the next reset would end in the ROM.  Seen once, no write in
             * this power-up */
            opt_refused = 1;
            state = BOOT_OPT_REFUSED;
        } else if (!ok) {
            opt_ok_valid = 0;
        } else if (!opt_ok_valid) {
            opt_ok_valid = 1;
            opt_ok_since = now;
        } else if (now - opt_ok_since >= BOOT_OPT_SETTLE_MS) {
            safe_outputs();
            hw_pin_write(PIN_PLL_CE, 0);
            regs_set16(REG_BOOT_OPT, (uint16_t)((o & 0x0Fu) | (BOOT_OPT_WAITING << 4)));
            if (hw_boot_opt_clear_sel() != 0)
                state = BOOT_OPT_FAILED;            /* the chip: it came back, so the programming failed */
            else
                return;                             /* the PC model: the reset follows this pass */
        }
    }
    uint16_t lines = 0;
#ifdef HEAT_ARM_PIN
    if (heat_armed) lines |= BOOT_OPT_HEAT_ARM;
#endif
#ifdef WDT_EN_PIN
    if (regs_get16(REG_CONTROL) & CTL_WDT_EN) lines |= BOOT_OPT_WDT_EN;
#endif
    regs_set16(REG_BOOT_OPT, (uint16_t)((o & 0x0Fu) | (state << 4) | ((o & HW_OPT_VERR) ? BOOT_OPT_VERR : 0u) | lines));
}
#endif

/* the stuck-loop trip itself: the arm line down (rp14), every PWM to zero, the loops held off (temperature_cycle) */
static void stuck_trip(int k)
{
    stuck_mask |= (uint8_t)(1u << k);
#ifdef HEAT_ARM_PIN
    hw_pin_write(PIN_HEAT_ARM, 0);
    heat_armed = 0;
#endif
    for (int g = 0; g < HEATER_N; g++) {
        heater_reset(g);
        hw_heater_pwm(g, 0);
    }
    v.alert_latch |= ST_HEATER_FAULT;
}

static void heater_current_check(uint32_t now)
{
    if (!have_tm || v.therm) {                       /* the hardware cut-off zeroes the current on purpose */
        for (int k = 0; k < HEATER_N; k++)
            heater_fault_timing[k] = stuck_timing[k] = 0;
        return;
    }
    for (int k = 0; k < HEATER_N; k++) {
        uint32_t cmd = (uint32_t)(heater_mw(k) * 1000.0f / (float)v5_mv());
        uint32_t meas = v.tm.heat_ma[k];
        /* the stuck-loop trip first (2 s, against the fault's 3 s) */
        if (meas > cmd + HEATER_STUCK_MA || meas > HEATER_GROUP_MAX_MA + HEATER_STUCK_OVER_MA) {
            if (!stuck_timing[k]) {
                stuck_timing[k] = 1;
                stuck_since[k] = now;
            } else if (now - stuck_since[k] >= HEATER_STUCK_MS && !(stuck_mask & (1u << k))) {
                stuck_trip(k);
            }
        } else {
            stuck_timing[k] = 0;
        }
        uint32_t d = meas > cmd ? meas - cmd : cmd - meas;
        if (d > HEATER_I_FAULT_MA + cmd / 10) {
            if (!heater_fault_timing[k]) {
                heater_fault_timing[k] = 1;
                heater_fault_since[k] = now;
            } else if (now - heater_fault_since[k] >= HEATER_I_FAULT_MS) {
                faults |= (uint16_t)FAULT_HEATER(k);
            }
        } else {
            heater_fault_timing[k] = 0;
        }
    }
}

/* ---- host requests --------------------------------------------------------------------------------------------- */
static void handle_events(void)
{
    uint16_t clr = 0;
    uint32_t ev = regs_take_events(&clr);
    if (!ev)
        return;
    if (ev & EV_ALERT_CLEAR)
        v.alert_latch &= (uint16_t)~clr;
    if (ev & EV_REF_HZ) {
        ref_from_host = 1;
        regs_set32(REG_REF_HZ, regs_host_ref_hz());
        pll_request(regs_host_ref_hz(), 0);
    }
    if (ev & EV_SYSREF_DELAY)
        pll_set_sysref_delay(regs_get16(REG_SYSREF_DELAY));
    if (ev & EV_ATTEN_A)
        atten_pending |= 1;
    if (ev & EV_ATTEN_B)
        atten_pending |= 2;
    if (ev & EV_HEATER_CFG) {
        gain_pct = regs_get16(REG_HEATER_GAIN_PCT);
        apply_cap();                                /* HEATER_MAX_MW may have changed */
    }
    if (ev & EV_SETPOINT) {                         /* a new set point: the warm-up and the settling start again */
        warmup_start = hw_millis();
        warmup_done = 0;
        settle_restart(hw_millis());
    }
    if (ev & EV_CAL)
        apply_cal();
    if (ev & EV_CONTROL) {
        uint16_t c = regs_get16(REG_CONTROL);
        if (c & CTL_PLL_REPROG) {
            pll_request(pll_ref_hz(), !ref_from_host);
            regs_clear16(REG_CONTROL, CTL_PLL_REPROG);
        }
        if (c & CTL_PLL_SYNC) {
            pll_sync_pulse();
            regs_clear16(REG_CONTROL, CTL_PLL_SYNC);
        }
        if (c & CTL_CAL_SAVE) {
            save_cal();
            regs_clear16(REG_CONTROL, CTL_CAL_SAVE);
        }
    }
    if (ev & EV_IDENTIFY) {
        identifying = 1;
        identify_until = hw_millis() + IDENTIFY_MS;
    }
    if (ev & EV_WDT_TEST) {                         /* everything safe, then no more kicks: the watchdog resets us */
        safe_outputs();
        hw_pin_write(PIN_PLL_CE, 0);
#ifdef HEAT_ARM_PIN
        hw_pin_write(PIN_HEAT_ARM, 0);
        heat_armed = 0;
#endif
        wdt_test = 1;
    }
    if (ev & EV_BOOTLOADER) {
        safe_outputs();
        hw_pin_write(PIN_PLL_CE, 0);
#ifdef HEAT_ARM_PIN
        hw_pin_write(PIN_HEAT_ARM, 0);              /* the reset would do it: the ROM drives two set lines high */
        heat_armed = 0;
#endif
#ifdef WDT_EN_PIN
        hw_pin_write(PIN_WDT_EN, 0);                /* (the ROM leaves PA0 floating: off, as here) */
#endif
        hw_enter_bootloader();
    }
}

/* ---- the LTC6957-1's input filter ------------------------------------------------------------------------------- */
static void ref_filter(void)
{
    uint16_t f = regs_get16(REG_REF_FILT);
    int a;
    if (f & REF_FILT_MANUAL) {
        a = f & 1;
    } else {
        a = pll_ref_hz() >= REF_FILTA_LOW_FROM_HZ ? 0 : 1;
        uint16_t now = (uint16_t)(a | REF_FILT_FILTB);       /* FILTB is strapped high */
        if ((f & 3u) != now)
            regs_set16(REG_REF_FILT, now);
    }
    hw_pin_write(PIN_REF_FILTA, a);
}

/* ---- band select ------------------------------------------------------------------------------------------------
 * Each channel whose BAND row differs from the one its lines select is muted first (FF_EN_x low resets its NB7V52M
 * through the 74LVC1G08), so no RF passes while its two PE42540s move.  V1 moves first; V2, when it moves too,
 * BAND_EDGE_GAP_US later (the PE42540's 25 kHz switching rate with its internal negative generator), so the
 * switches sit on a third throw meanwhile; the second switch follows through its V1 inverter.  The channel stays
 * muted for BAND_SETTLE_US after the last edge.  The wait happens even with the channel already muted, because the
 * output gate may open on the very next pass of the main loop.  FF_EN_x then goes back to the level it had;
 * outputs() re-evaluates the gate straight after. */
static void band_apply(void)
{
    uint8_t want = (uint8_t)(regs_get16(REG_BAND) & BAND_WRITABLE);
    uint8_t change = 0;
    int gap = 0;
    for (int ch = 0; ch < 2; ch++) {
        unsigned from = BAND_CODE(band_now, ch), to = BAND_CODE(want, ch);
        if (from == to)
            continue;
        change |= (uint8_t)(1u << ch);
        if (band_ctl[ch][from].v1 != band_ctl[ch][to].v1 && band_ctl[ch][from].v2 != band_ctl[ch][to].v2)
            gap = 1;
    }
    if (!change)
        return;
    for (int ch = 0; ch < 2; ch++)
        if (change & (1u << ch))
            hw_pin_write(ff_en_pin[ch], 0);
    band_lines(change, want, gap);
    hw_delay_us(BAND_SETTLE_US);
    band_now = want;
    v.band = band_now;
    for (int ch = 0; ch < 2; ch++)
        if (change & (1u << ch))
            hw_pin_write(ff_en_pin[ch], v.ff_en);
}

/* ---- outputs, the alert latch, LEDs, STATUS --------------------------------------------------------------------- */
static void blink(out_pin_t pin, uint32_t now, uint32_t half_period_ms) { led(pin, (int)((now / half_period_ms) & 1)); }

static void outputs(uint32_t now)
{
    uint16_t ctl = regs_get16(REG_CONTROL);
    int tx_en = hw_tx_en();

    v.refclk_on = (uint8_t)((ctl & CTL_REFCLK_AUTO) && pll_ready());
    hw_refbuf_sel(v.refclk_on ? REFBUF_INPUT : REFBUF_HIZ);

    v.ff_en = (uint8_t)((ctl & CTL_OUTPUT_EN) && pll_locked() && pll_ready() && !v.overtemp && !v.warmup);
    hw_pin_write(PIN_FF_EN_A, v.ff_en);
    hw_pin_write(PIN_FF_EN_B, v.ff_en);
    v.outputs_on = (uint8_t)(v.ff_en && tx_en);

    /* the heaters limited by the USB-C source: on USB alone, held off for want of a 3.0 A advertisement, or the
     * limiter's cap below what the loops ask (and below the host's own HEATER_MAX_MW) */
    v.usb_limit = (uint8_t)(v.source == SRC_USB && (ctl & CTL_HEATERS_ON) &&
                            (v.cc_class != CC_3A0 || source_cap_mw == 0 ||
                             (source_cap_mw < regs_get16(REG_HEATER_MAX_MW) &&
                              heater_demand_mw() > (float)source_cap_mw + 10.0f)));
    /* latched events */
    v.rail_bad = (uint8_t)(adc_rail_bad || v.mon_rail_bad);
    v.gnss_bad = gnss_bad.on;
    if (v.usb_limit)
        v.alert_latch |= ST_USB_LIMIT;
    if (v.therm)
        v.alert_latch |= ST_THERM;
    if (v.gnss_bad)
        v.alert_latch |= ST_GNSS_BAD;
    if ((faults & FAULT_MONS) || v.faults2 || sensors_faults())
        v.alert_latch |= ST_MON_FAULT;
    if (sensors_alarm())
        v.alert_latch |= ST_SENS_ALARM;
    if (pll_lock_losses() != last_losses) {
        last_losses = pll_lock_losses();
        v.alert_latch |= AL_LOCK_LOST;
    }
    if (v.overtemp)
        v.alert_latch |= ST_OVERTEMP;
    if (v.rail_bad)
        v.alert_latch |= ST_RAIL_BAD;
    if (faults & FAULT_SENSORS)
        v.alert_latch |= ST_SENSOR_FAULT;
    if (faults & (FAULT_HEATERS | FAULT_NOT_ARMED))
        v.alert_latch |= ST_HEATER_FAULT;
    /* what the latch takes: CONTROL[8]-[11] were ALERT_N's masks; with the pin gone (2026-11-27) they say which of
     * the optional events the latch holds, so the latch is what the pin showed (latch AND mask) and the FPGA's poll
     * of it (gateware/firmware/pmcu.c) sees the same alerts.  Clearing a mask bit drops that event at once, as the
     * pin rose at once */
    uint16_t mask = AL_ALWAYS | ((ctl & CTL_ALERT_LOCK) ? AL_LOCK_LOST : 0) | ((ctl & CTL_ALERT_ZONE) ? AL_ZONE : 0) |
                    ((ctl & CTL_ALERT_USB) ? ST_USB_LIMIT : 0) | ((ctl & CTL_ALERT_SENS) ? ST_SENS_ALARM : 0);
    v.alert_latch &= mask;

    /* LEDs.  Each pin is written once a round: a second write over the first is a flicker at the loop's rate (the pod's
     * emulator, 2026-12-24).  identify: both flash together at 4 Hz for IDENTIFY_MS, whatever else they would show */
    if (identifying && (int32_t)(now - identify_until) >= 0)
        identifying = 0;
    if (identifying)
        blink(PIN_LED_LOCK, now, 125);
    else if (pll_locked())
        led(PIN_LED_LOCK, 1);
    else if (pll_state() == PLL_OFF)
        led(PIN_LED_LOCK, 0);
    else
        blink(PIN_LED_LOCK, now, 125);
    if (identifying)
        blink(PIN_LED_HEAT, now, 125);
    else if (v.overtemp || v.therm || (faults & (FAULT_SENSORS | FAULT_HEATERS | FAULT_NOT_ARMED)) || stuck_mask)
        blink(PIN_LED_HEAT, now, 125);
    else if (!(ctl & CTL_HEATERS_ON))
        led(PIN_LED_HEAT, 0);
    else if (v.zone_ok)
        led(PIN_LED_HEAT, 1);
    else
        blink(PIN_LED_HEAT, now, 500);

    uint16_t st = 0;
    if (pll_locked()) st |= ST_PLL_LOCKED | ST_REF_PRESENT;   /* the pMCU sees the reference only through lock */
    if (v.refclk_on) st |= ST_REFCLK_ON;
    if (v.outputs_on) st |= ST_OUTPUTS_ON;
    if (v.zone_ok) st |= ST_ZONE_OK;
    if (v.rail_bad) st |= ST_RAIL_BAD;
    if (v.overtemp) st |= ST_OVERTEMP;
    if (tx_en) st |= ST_TX_EN;
    if (v.warmup) st |= ST_WARMUP;
    if (faults & FAULT_SENSORS) st |= ST_SENSOR_FAULT;
    if ((faults & (FAULT_HEATERS | FAULT_NOT_ARMED)) || stuck_mask) st |= ST_HEATER_FAULT;
    if (v.therm) st |= ST_THERM;
    if ((faults & FAULT_MONS) || v.faults2 || sensors_faults()) st |= ST_MON_FAULT;
    if (sensors_alarm()) st |= ST_SENS_ALARM;
    if (v.gnss_bad) st |= ST_GNSS_BAD;
    if (v.usb_limit) st |= ST_USB_LIMIT;
    v.status = st;
    v.faults = faults;
    regs_set16(REG_STATUS, st);
    regs_set16(REG_ALERT_LATCH, v.alert_latch);
    regs_set16(REG_FAULTS, faults);
    regs_set16(REG_FAULTS2, v.faults2);
    regs_set16(REG_RAIL_BAD, (uint16_t)(v.rail_bad_bits | (adc_rail_bad ? RB_ADC : 0u)));
    regs_set16(REG_POWER_SOURCE, v.source);
    regs_set32(REG_UPTIME_S, now / 1000u);
    regs_set32(REG_PPS_COUNT, hw_pps_count());
    regs_set16(REG_LOCK_LOSSES, pll_lock_losses());
    regs_set16(REG_PLL_STATE, (uint16_t)(pll_state() | (pll_plan_index() << 8)));
    uint16_t ee = 0;
    for (int k = 0; k < TMP117_N; k++)
        ee |= (uint16_t)(tmp117_ee_result(k) << (4 * k));
    regs_set16(REG_TMP117_EEPROM, ee);
    regs_set16(REG_BAND_DRIVEN, band_now);
    if (!ref_from_host)
        regs_set32(REG_REF_HZ, pll_ref_hz());
#ifdef WDT_EN_PIN
    hw_pin_write(PIN_WDT_EN, (ctl & CTL_WDT_EN) ? 1 : 0);   /* the FPGA's watchdog, as CONTROL[13] says */
#endif
    /* the heaters' state beyond STATUS: armed, the stored start, at a limit, ready, the calibration's set point */
    int16_t sp = (int16_t)regs_get16(REG_SETPOINT), at = cal16(CAL_AT_SETPOINT);
    int tagged = setpoint_ok(at);
    int d = sp - at;
    uint16_t hs = 0;
    if (heat_armed) hs |= HS_ARMED;
    if (faults & FAULT_NOT_ARMED) hs |= HS_NOT_ARMED;
    hs |= (uint16_t)(stuck_mask << 12);
    if ((uint16_t)cal16(CAL_HEAT_AUTO) == CAL_HEAT_AUTO_ON) hs |= HS_AUTOSTART;
    if (at_limit.on) hs |= HS_AT_LIMIT;
    if (!tx_en && !(ctl & (CTL_OUTPUT_EN | CTL_HEATERS_ON)) && regs_get16(REG_ATTEN_A) == 127 &&
        regs_get16(REG_ATTEN_B) == 127)
        hs |= HS_PARKED;
    if (ready_grade) hs |= (uint16_t)(HS_READY | (ready_grade << 8));
    if (!tagged) hs |= HS_CAL_UNTAGGED | HS_CAL_MISMATCH;
    else if (d > SETPOINT_CAL_TOL_C100 || d < -SETPOINT_CAL_TOL_C100) hs |= HS_CAL_MISMATCH;
    regs_set16(REG_HEAT_STATE, hs);
}

void app_poll(void)
{
    uint32_t now = hw_millis();
    if (wdt_test)
        return;                                     /* KEY_WDT_TEST: the outputs are safe; wait for the watchdog */
    hw_watchdog_kick();
    /* THERM_N low is a sensor above its limit only while HEAT_ARM feeds its pull-up (rp14); not armed, it rests low */
    v.therm = (uint8_t)(heat_armed && !hw_therm_n());
#ifdef HEAT_SUPPLY_GATED
    {
        uint8_t up = (uint8_t)(heat_armed && hw_therm_n());     /* THERM_N high: U1311 passes +5V_HEAT */
        if (!up) {
            heat_supply_cand = heat_supply_up = 0;
        } else if (!heat_supply_cand) {
            heat_supply_cand = 1;
            heat_supply_since = now;
        } else if (now - heat_supply_since >= HEAT_SUPPLY_SETTLE_MS) {
            heat_supply_up = 1;
        }
    }
#endif

    if (hw_adc_poll(codes)) {
        on_scan(now);
        heater_current_check(now);
    }
    handle_events();
    if (wdt_test)
        return;                                     /* KEY_WDT_TEST taken just now: nothing more runs */
    rail_gates();
    pll_poll(now, have_tm && pll_rail_ok);

    /* attenuators: whenever +3V3_RF comes (back) up, and on every write */
    if (rf_rail_ok && !rf_was_ok)
        atten_pending = 3;
    rf_was_ok = rf_rail_ok;
    if (atten_pending && rf_rail_ok && pll_state() != PLL_OFF) {     /* SPI is live only with +3V3_PLL up */
        if (atten_pending & 1)
            pe43711_set(0, (uint8_t)regs_get16(REG_ATTEN_A));
        if (atten_pending & 2)
            pe43711_set(1, (uint8_t)regs_get16(REG_ATTEN_B));
        atten_pending = 0;
    }

    ref_filter();
    band_apply();
#ifdef HEAT_ARM_PIN
    arm_poll();
#endif
    if (tmp117_poll(now))
        temperature_cycle(now);
    if (tmp117_ee_done() && monitor_poll(now))    /* after the TMP117s' boot check: the bus is shared (sensbus.c) */
        monitor_cycle(now);
    if (tmp117_ee_done()) {
        sensors_poll(now, have_tm ? v.tm.vdda_mv : 3300u, regs_cal());
        uint32_t cc[2];
        int got = sensors_cc_take(cc);          /* U1204's CC lines, every SENS_CC_PERIOD_MS */
        if (got)
            usb_cc(got, cc);
    }
    if (v.overtemp || stuck_mask)                    /* belt and braces: heaters off between cycles too */
        for (int k = 0; k < HEATER_N; k++)
            hw_heater_pwm(k, 0);
    outputs(now);
#ifdef BOOT0_STRAP
    boot_strap(now);
#endif
}

const app_view_t *app_view(void) { return &v; }
