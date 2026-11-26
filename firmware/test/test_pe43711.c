/* test_pe43711.c - the attenuation word and its bit order, against the shift-register model (Figure 2: the first
 * bit in ends at Q0 = D0; D7 must be 0; LE's rising edge latches). */
#include "t.h"
#include "sim.h"
#include "pe43711.h"

static void t_words(void)
{
    for (int q = 0; q <= 127; q++) {
        CHECK_EQ(pe43711_word((uint8_t)q), q);
        uint8_t b = pe43711_spi_byte((uint8_t)q), back = 0;
        for (int i = 0; i < 8; i++)            /* the bit sent first (MSB on the wire) is D0 */
            if (b & (0x80 >> i))
                back |= (uint8_t)(1 << i);
        CHECK_EQ(back, q);
        CHECK_EQ(b & 1, 0);                     /* D7, sent last, is 0 */
    }
    CHECK_EQ(pe43711_word(200), 127);
    /* the data sheet's example: 12.5 dB -> 4 x 12.5 = 50 -> 00110010 */
    CHECK_EQ(pe43711_word(50), 0x32);
}

static void t_through_the_model(void)
{
    sim_reset();
    sim_advance_us(LDO_SOFTSTART_US + 1000);   /* +3V3_RF up (the attenuators ignore LE while unpowered) */
    hw_spi_enable(1);
    for (int q = 0; q <= 127; q++) {
        pe43711_set(0, (uint8_t)q);
        CHECK_EQ(sim_atten(0), q);
        pe43711_set(1, (uint8_t)(127 - q));
        CHECK_EQ(sim_atten(1), 127 - q);
        CHECK_EQ(sim_atten(0), q);              /* the other channel's latch did not move */
    }
    CHECK_EQ(sim_pin(PIN_ATTA_LE), 0);          /* LE idles low */
    CHECK_EQ(sim_pin(PIN_ATTB_LE), 0);
}

TESTS(pe_tests) = { T(t_words), T(t_through_the_model), { 0, 0 } };
