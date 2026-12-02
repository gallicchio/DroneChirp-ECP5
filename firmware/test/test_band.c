/* test_band.c - the band select (INTERFACES.md 3.3 pins 3, 22, 24, 31; 3.6 BAND at 0x5A, BAND_DRIVEN at 0x5C):
 * rev B's four filter rows A-D per channel between two PE42540s.  The register's power-on value, every code on each
 * channel, read/write and masking over the simulated SYZYGY bus; the V1/V2 pin levels for each row on each channel
 * (the channels are mirror images, so their codes differ), checked against sim.c's PE42540 model, which reads
 * gen/bank.py's table through test/gen/band_table.h, independently of the firmware's table; the pulls (A up: row C,
 * B down: row D); the change sequence (FF_EN_x low, V1, V2 at least BAND_EDGE_GAP_US later if it moves too,
 * >= BAND_SETTLE_US, FF_EN_x back) with no RF while the switches move and no two edges faster than the switch's
 * 25 kHz; and that the old functions of PC15 (LED_TX) and PC7 (REF_FILTB) no longer drive those pins. */
#include "t.h"
#include "sim.h"
#include "app.h"
#include "regs.h"
#include "config.h"
/* REF_FILT at the default reference: FILTB (bit 1) always 1, FILTA by config.h's rule (low from 100 MHz: 125 MHz) */
#define REF_FILT_AT_DEFAULT (2u | (REF_HZ_DEFAULT >= REF_FILTA_LOW_FROM_HZ ? 0u : 1u))

_Static_assert(BAND_SETTLE_US >= SIM_BAND_SETTLE_MIN_US, "the band wait must cover the PE42540's 45 us settling");
_Static_assert(BAND_EDGE_GAP_US >= SIM_BAND_EDGE_GAP_MIN_US, "V1 to V2 must respect the PE42540's 25 kHz");
_Static_assert(BAND_SETTLE_US >= BAND_EDGE_GAP_US, "the settle wait also spaces one change from the next");

/* the brief's codes (gen/bank.py BAND_CODE) as (V1, V2) on the pMCU's pins, per channel, written out here rather
 * than taken from app.c or gen/bank.py (check_bands() compares all three) */
static const struct { int v1, v2; } want_pins[2][4] = {
    { [BAND_ROW_A] = { 0, 0 }, [BAND_ROW_B] = { 0, 1 }, [BAND_ROW_C] = { 1, 1 }, [BAND_ROW_D] = { 1, 0 } },   /* A */
    { [BAND_ROW_A] = { 1, 0 }, [BAND_ROW_B] = { 1, 1 }, [BAND_ROW_C] = { 0, 1 }, [BAND_ROW_D] = { 0, 0 } },   /* B */
};
static const int want_pull[2] = { 1, 0 };            /* A's lines pulled up, B's down */
static const int want_pull_row[2] = { BAND_ROW_C, BAND_ROW_D };
static const out_pin_t v1_pin[2] = { PIN_BAND_A_V1, PIN_BAND_B_V1 }, v2_pin[2] = { PIN_BAND_A_V2, PIN_BAND_B_V2 };
static const out_pin_t ff_pin[2] = { PIN_FF_EN_A, PIN_FF_EN_B };

static void warm_all(double c) { for (int k = 0; k < 4; k++) env.temp_c[k] = c; }

/* a running board: warm, outputs requested, TX_EN high, so both flip-flops are enabled */
static void boot_running(void)
{
    sim_boot();
    env.tx_en = 1;
    warm_all(65.0);
    sim_run_ms(1000);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(2);
}

static int is_band_line(out_pin_t p, int ch) { return p == v1_pin[ch] || p == v2_pin[ch]; }

/* the first edge of `pin` to `level` in the log at or after index `from`, or -1 */
static int find_edge(int from, out_pin_t pin, int level)
{
    for (int i = from; i < sim_edges_n; i++)
        if (sim_edges[i].pin == pin && sim_edges[i].level == level)
            return i;
    return -1;
}

static int band_edges(int ch)
{
    int n = 0;
    for (int i = 0; i < sim_edges_n; i++)
        n += is_band_line(sim_edges[i].pin, ch);
    return n;
}

/* the first / last band-line edge of channel ch in the log, or -1 */
static int first_band_edge(int ch)
{
    for (int i = 0; i < sim_edges_n; i++)
        if (is_band_line(sim_edges[i].pin, ch))
            return i;
    return -1;
}

static int last_band_edge(int ch)
{
    int r = -1;
    for (int i = 0; i < sim_edges_n; i++)
        if (is_band_line(sim_edges[i].pin, ch))
            r = i;
    return r;
}

static uint64_t edge_gap_us(int a, int b) { return sim_edges[b].us - sim_edges[a].us; }

/* both channels' pins, the model's filter row and the registers agree with `val` */
static void check_bands(uint16_t val)
{
    for (int ch = 0; ch < 2; ch++) {
        unsigned code = BAND_CODE(val, ch);
        CHECK_EQ(sim_pin(v1_pin[ch]), want_pins[ch][code].v1);
        CHECK_EQ(sim_pin(v2_pin[ch]), want_pins[ch][code].v2);
        CHECK_EQ(sim_band_row(ch), (int)code);        /* both PE42540s on the row gen/sch_bands.py gives the code */
    }
    CHECK_EQ(pod_reg16(REG_BAND), val);
    CHECK_EQ(pod_reg16(REG_BAND_DRIVEN), val);
    CHECK_EQ(app_view()->band, val);
}

static void t_power_on(void)
{
    /* the pulls (A's up, B's down) hold channel A on row C and B on row D before the firmware runs; app_init keeps
     * them, without an edge */
    sim_reset();
    for (int ch = 0; ch < 2; ch++) {
        CHECK_EQ(sim_band_pull(ch), want_pull[ch]);   /* gen/bank.py PULL agrees with the brief */
        CHECK_EQ(sim_pin(v1_pin[ch]), want_pull[ch]);
        CHECK_EQ(sim_pin(v2_pin[ch]), want_pull[ch]);
        CHECK_EQ(sim_band_row(ch), want_pull_row[ch]);
    }
    CHECK_EQ(sim_band_throw(0, 0), 4);                /* A, row C: SW1 on RF4 (H H), SW2 on RF3 (L H) */
    CHECK_EQ(sim_band_throw(0, 1), 3);
    CHECK_EQ(sim_band_throw(1, 0), 1);                /* B, row D: SW1 on RF1 (L L), SW2 on RF2 (H L) */
    CHECK_EQ(sim_band_throw(1, 1), 2);
    app_init();
    CHECK_EQ(sim_band_switches[0] + sim_band_switches[1], 0);
    CHECK_EQ(app_view()->band, BAND_DEFAULT);
    sim_run_ms(100);
    CHECK_EQ(BAND_DEFAULT, 0x000E);
    check_bands(0x000E);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), 0);
    /* lines found against their pulls at start-up (whatever left them so: A low, row A; B high, row B) are driven
     * back to the pulls' rows by app_init, with both channels muted and V2 a switching period after V1 */
    sim_reset();
    for (int ch = 0; ch < 2; ch++) {
        hw_pin_write(v1_pin[ch], !want_pull[ch]);
        hw_pin_write(v2_pin[ch], !want_pull[ch]);
    }
    CHECK_EQ(sim_band_row(0), BAND_ROW_A);
    CHECK_EQ(sim_band_row(1), BAND_ROW_B);
    sim_advance_us(1000);
    sim_band_hot_switches = sim_band_fast_edges = 0;
    app_init();
    for (int ch = 0; ch < 2; ch++) {
        CHECK_EQ(sim_pin(v1_pin[ch]), want_pull[ch]);
        CHECK_EQ(sim_pin(v2_pin[ch]), want_pull[ch]);
        CHECK_EQ(sim_band_row(ch), want_pull_row[ch]);
    }
    CHECK_EQ(sim_pin(PIN_FF_EN_A) | sim_pin(PIN_FF_EN_B), 0);
    CHECK_EQ(sim_band_hot_switches, 0);
    CHECK_EQ(sim_band_fast_edges, 0);
    /* the host's choice does not survive a reset: the pod comes back on rows C and D */
    sim_run_ms(100);
    pod_wreg16(REG_BAND, BAND_PAIR(BAND_ROW_A, BAND_ROW_A));
    sim_run_ms(2);
    check_bands(0x0000);
    sim_boot();
    sim_run_ms(100);
    check_bands(BAND_DEFAULT);
}

static void t_every_code(void)
{
    /* all sixteen pairs of codes: each channel through all four rows with the other in each of its four */
    sim_boot();
    sim_run_ms(100);
    for (unsigned b = 0; b < 4; b++) {
        for (unsigned a = 0; a < 4; a++) {
            uint16_t val = BAND_PAIR(a, b);
            uint32_t sw_b = sim_band_switches[1];
            unsigned b_before = BAND_CODE(pod_reg16(REG_BAND_DRIVEN), 1);
            pod_wreg16(REG_BAND, val);
            sim_run_ms(2);
            check_bands(val);
            if (b_before == b)
                CHECK_EQ(sim_band_switches[1], sw_b);  /* the unchanged channel's lines did not move */
        }
    }
    /* one byte at 0x405A is a whole write; the same value again moves nothing */
    uint8_t one = (uint8_t)BAND_PAIR(BAND_ROW_D, BAND_ROW_B);
    pod_write(0x4000 + REG_BAND, &one, 1);
    sim_run_ms(2);
    check_bands(one);
    uint32_t sw0 = sim_band_switches[0] + sim_band_switches[1];
    pod_wreg16(REG_BAND, one);
    sim_run_ms(2);
    CHECK_EQ(sim_band_switches[0] + sim_band_switches[1], sw0);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), 0);
    CHECK_EQ(pod_reg16(REG_TMP117_EEPROM) & 0xF, 1);             /* the neighbours are untouched */
    CHECK_EQ(pod_reg16(REG_REF_FILT), REF_FILT_AT_DEFAULT);
    CHECK_EQ(sim_band_fast_edges, 0);
}

static void t_masking(void)
{
    sim_boot();
    sim_run_ms(100);
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    /* [15:4] set: [3:0] = 0110 (A row C, B row B) is taken, the rest dropped (read back 0) and counted once */
    pod_wreg16(REG_BAND, 0xFFF6);
    sim_run_ms(2);
    check_bands(0x0006);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 1);
    /* the high byte alone holds nothing writable: the rows stay, the write is counted */
    uint8_t hi = 0x01;
    pod_write(0x4000 + REG_BAND + 1, &hi, 1);
    sim_run_ms(2);
    check_bands(0x0006);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 2);
    /* all ones: both on row D, counted */
    pod_wreg16(REG_BAND, 0xFFFF);
    sim_run_ms(2);
    check_bands(0x000F);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 3);
    /* BAND_DRIVEN is read-only: two bytes rejected, nothing moves */
    uint32_t sw0 = sim_band_switches[0] + sim_band_switches[1];
    pod_wreg16(REG_BAND_DRIVEN, 0x0000);
    sim_run_ms(2);
    check_bands(0x000F);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0 + 5);
    CHECK_EQ(sim_band_switches[0] + sim_band_switches[1], sw0);
}

static void t_change_sequence(void)
{
    boot_running();
    CHECK_EQ(sim_pin(PIN_FF_EN_A) & sim_pin(PIN_FF_EN_B), 1);
    CHECK(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON);

    /* channel A row C (H H) -> row A (L L), both lines fall, while both channels run: mute A, V1, the switching
     * period, V2, wait, unmute; B (on row D) sees no edge at all */
    sim_edges_clear();
    pod_wreg16(REG_BAND, BAND_PAIR(BAND_ROW_A, BAND_ROW_D));
    sim_run_ms(2);
    int mute = find_edge(0, PIN_FF_EN_A, 0), first = first_band_edge(0), last = last_band_edge(0);
    int back = find_edge(0, PIN_FF_EN_A, 1);
    CHECK_EQ(band_edges(0), 2);
    CHECK(mute >= 0 && first > mute && back > last);
    if (mute >= 0 && first > mute && back > last) {
        CHECK_EQ(sim_edges[first].pin, PIN_BAND_A_V1);          /* V1 first */
        CHECK(edge_gap_us(first, last) >= BAND_EDGE_GAP_US);     /* V2 a switching period later */
        CHECK(edge_gap_us(last, back) >= BAND_SETTLE_US);
        CHECK(edge_gap_us(mute, back) < 1000);                   /* muted for well under a millisecond */
    }
    CHECK_EQ(sim_edges_n, 4);
    CHECK_EQ(band_edges(1), 0);
    check_bands(BAND_PAIR(BAND_ROW_A, BAND_ROW_D));
    CHECK_EQ(sim_pin(PIN_FF_EN_A), 1);
    CHECK(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON);

    /* row A (L L) -> row D (H L): only V1 moves, and no gap is spent */
    sim_edges_clear();
    pod_wreg16(REG_BAND, BAND_PAIR(BAND_ROW_D, BAND_ROW_D));
    sim_run_ms(2);
    CHECK_EQ(sim_edges_n, 3);
    CHECK_EQ(find_edge(0, PIN_BAND_A_V1, 1), 1);
    CHECK_EQ(find_edge(0, PIN_BAND_A_V2, 0), -1);
    if (sim_edges_n == 3) {
        CHECK(edge_gap_us(1, 2) >= BAND_SETTLE_US);
        CHECK(edge_gap_us(0, 2) < BAND_SETTLE_US + BAND_EDGE_GAP_US);
    }
    check_bands(BAND_PAIR(BAND_ROW_D, BAND_ROW_D));

    /* both channels in one write (A row D H L -> row B L H: V1 down, V2 up; B row D L L -> row C L H: V2 up): both
     * muted before either moves, A's V2 a switching period after its V1, one wait, both back, each at least
     * BAND_SETTLE_US after its last move */
    uint16_t both = BAND_PAIR(BAND_ROW_B, BAND_ROW_C);
    sim_edges_clear();
    pod_wreg16(REG_BAND, both);
    sim_run_ms(2);
    CHECK_EQ(band_edges(0), 2);
    CHECK_EQ(band_edges(1), 1);
    int last_mute = -1, first_move = sim_edges_n;
    for (int ch = 0; ch < 2; ch++) {
        int m = find_edge(0, ff_pin[ch], 0), f = first_band_edge(ch), l = last_band_edge(ch);
        int r = find_edge(0, ff_pin[ch], 1);
        CHECK(m >= 0 && f > m && r > l);
        if (m >= 0 && f > m && r > l)
            CHECK(edge_gap_us(l, r) >= BAND_SETTLE_US);
        if (m > last_mute) last_mute = m;
        if (f >= 0 && f < first_move) first_move = f;
    }
    CHECK(last_mute < first_move);
    {
        int a1 = find_edge(0, PIN_BAND_A_V1, 0), a2 = find_edge(0, PIN_BAND_A_V2, 1);
        CHECK(a1 >= 0 && a2 > a1);
        if (a1 >= 0 && a2 > a1)
            CHECK(edge_gap_us(a1, a2) >= BAND_EDGE_GAP_US);
    }
    check_bands(both);
    CHECK_EQ(sim_pin(PIN_FF_EN_A) & sim_pin(PIN_FF_EN_B), 1);

    /* a muted channel still waits (the gate could open on the next pass), and is not enabled by the change */
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_FF_EN_A) | sim_pin(PIN_FF_EN_B), 0);
    sim_edges_clear();
    sim_max_poll_us = 0;
    pod_wreg16(REG_BAND, BAND_DEFAULT);
    sim_run_ms(2);
    CHECK(sim_max_poll_us >= BAND_SETTLE_US);
    CHECK_EQ(find_edge(0, PIN_FF_EN_A, 1), -1);
    CHECK_EQ(find_edge(0, PIN_FF_EN_B, 1), -1);
    check_bands(BAND_DEFAULT);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);    /* and the outputs come back on request */
    sim_run_ms(2);
    CHECK(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON);

    /* no RF through a switch in transit at any point: every line edge had FF_EN_x low, no FF_EN_x rose within the
     * PE42540's 45 us of one, and no two edges of a channel came faster than its 25 kHz */
    CHECK_EQ(sim_band_hot_switches, 0);
    CHECK_EQ(sim_band_fast_edges, 0);
    CHECK(sim_max_poll_us < 2000);                               /* a pass with a band change stays under 2 ms */
}

static void t_back_to_back(void)
{
    /* host writes faster than the main loop: every change still waits, so each channel's changes are at least
     * BAND_SETTLE_US apart, and within one its two edges at least BAND_EDGE_GAP_US */
    static const uint8_t seq_a[8] = { 3, 1, 2, 0, 3, 1, 2, 0 }, seq_b[8] = { 2, 0, 3, 1, 2, 0, 3, 1 };
    boot_running();
    sim_edges_clear();
    for (int i = 0; i < 8; i++) {
        regs_stage(REG_BAND, (uint8_t)BAND_PAIR(seq_a[i], seq_b[i]));   /* as the I2C interrupt does: no bus time */
        regs_commit();
        app_poll();                                                    /* no time passes but the waits themselves */
    }
    for (int ch = 0; ch < 2; ch++) {
        int moves = 0, spaced = 1;
        uint64_t prev = 0;
        for (int i = 0; i < sim_edges_n; i++) {
            if (!is_band_line(sim_edges[i].pin, ch))
                continue;
            if (moves && sim_edges[i].us - prev < BAND_EDGE_GAP_US)
                spaced = 0;
            if (moves == 0 || sim_edges[i].us - prev >= BAND_SETTLE_US)   /* the next change; else its second edge */
                moves++;
            prev = sim_edges[i].us;
        }
        CHECK_EQ(moves, 8);
        CHECK(spaced);
    }
    sim_run_ms(2);
    check_bands(BAND_PAIR(seq_a[7], seq_b[7]));
    CHECK_EQ(sim_band_hot_switches, 0);
    CHECK_EQ(sim_band_fast_edges, 0);
    CHECK_EQ(sim_pin(PIN_FF_EN_A) & sim_pin(PIN_FF_EN_B), 1);
}

static void t_led_tx_and_filtb_gone(void)
{
    /* PC15 was LED_TX (it followed "outputs on") and PC7 was REF_FILTB (it followed REF_FILT[1] in manual mode).
     * Now they are BAND_A_V2 and BAND_B_V2: toggling TX_EN, the output request and the LTC6957-1 filter must leave
     * every band line still */
    boot_running();
    pod_wreg16(REG_BAND, BAND_PAIR(BAND_ROW_B, BAND_ROW_D));   /* PC15 (A's V2) high, PC7 (B's V2) low */
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_BAND_A_V2), 1);
    CHECK_EQ(sim_pin(PIN_BAND_B_V2), 0);
    sim_edges_clear();
    env.tx_en = 0;
    sim_run_ms(5);
    CHECK_EQ(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON, 0);
    env.tx_en = 1;
    sim_run_ms(5);
    pod_wreg16(REG_CONTROL, CONTROL_RUN);
    sim_run_ms(5);
    pod_wreg16(REG_CONTROL, CONTROL_RUN | CTL_OUTPUT_EN);
    sim_run_ms(5);
    CHECK(pod_reg16(REG_STATUS) & ST_OUTPUTS_ON);
    uint16_t bad0 = pod_reg16(REG_BAD_WRITES);
    pod_wreg16(REG_REF_FILT, REF_FILT_MANUAL);                  /* FILTA low and "FILTB low": FILTB stays 1 */
    sim_run_ms(2);
    CHECK_EQ(sim_pin(PIN_REF_FILTA), 0);
    CHECK_EQ(pod_reg16(REG_REF_FILT), REF_FILT_MANUAL | REF_FILT_FILTB);
    pod_wreg16(REG_REF_FILT, 0);
    sim_run_ms(2);
    CHECK_EQ(pod_reg16(REG_REF_FILT), REF_FILT_AT_DEFAULT);
    CHECK_EQ(sim_pin(PIN_REF_FILTA), REF_FILT_AT_DEFAULT & 1);
    CHECK_EQ(pod_reg16(REG_BAD_WRITES), bad0);                  /* a written FILTB bit is ignored, not counted */
    CHECK_EQ(band_edges(0) + band_edges(1), 0);
    check_bands(BAND_PAIR(BAND_ROW_B, BAND_ROW_D));
    CHECK_EQ(sim_band_hot_switches, 0);
}

static void t_model_catches_a_hot_switch(void)
{
    /* the zero counts above mean something: the model counts a line moved under RF, an enable too soon after, and
     * two edges faster than 25 kHz; and its Table 5 decode is the data sheet's */
    boot_running();
    CHECK_EQ(sim_band_hot_switches, 0);
    hw_pin_write(PIN_BAND_B_V2, !sim_pin(PIN_BAND_B_V2));       /* moved with FF_EN_B high */
    CHECK_EQ(sim_band_hot_switches, 1);
    hw_pin_write(PIN_FF_EN_A, 0);
    hw_pin_write(PIN_BAND_A_V1, 0);
    sim_advance_us(SIM_BAND_SETTLE_MIN_US / 2);
    hw_pin_write(PIN_FF_EN_A, 1);                                /* 22 us after the move: too soon */
    CHECK_EQ(sim_band_hot_switches, 2);
    hw_pin_write(PIN_FF_EN_A, 0);
    CHECK_EQ(sim_band_fast_edges, 0);
    hw_pin_write(PIN_BAND_A_V2, 0);                              /* 22 us after V1: faster than 25 kHz */
    CHECK_EQ(sim_band_fast_edges, 1);
    sim_advance_us(SIM_BAND_EDGE_GAP_MIN_US);
    hw_pin_write(PIN_BAND_A_V2, 1);                              /* 40 us later: allowed */
    CHECK_EQ(sim_band_fast_edges, 1);
    static const int v1s[4] = { 0, 1, 0, 1 }, v2s[4] = { 0, 0, 1, 1 };   /* Table 5: RF1, RF2, RF3, RF4 */
    static const int out_rf[4] = { 2, 1, 4, 3 };                 /* V1 inverted, V2 the same: RF1-RF2, RF3-RF4 */
    for (int k = 0; k < 4; k++) {
        hw_pin_write(PIN_FF_EN_A, 0);
        hw_pin_write(PIN_BAND_A_V1, v1s[k]);
        hw_pin_write(PIN_BAND_A_V2, v2s[k]);
        CHECK_EQ(sim_band_throw(0, 0), k + 1);
        CHECK_EQ(sim_band_throw(0, 1), out_rf[k]);
        hw_pin_write(PIN_FF_EN_B, 0);
        hw_pin_write(PIN_BAND_B_V1, v1s[k]);
        hw_pin_write(PIN_BAND_B_V2, v2s[k]);
        CHECK_EQ(sim_band_throw(1, 0), k + 1);                  /* the same switch, the same decode */
        CHECK_EQ(sim_band_throw(1, 1), out_rf[k]);
        /* but channel B's rows are mirrored: the throw that is A's row r is B's row 3 - r */
        CHECK_EQ(sim_band_row(1), 3 - sim_band_row(0));
    }
}

TESTS(band_tests) = {
    T(t_power_on), T(t_every_code), T(t_masking), T(t_change_sequence), T(t_back_to_back),
    T(t_led_tx_and_filtb_gone), T(t_model_catches_a_hot_switch), { 0, 0 },
};
