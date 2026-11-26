/* pe43711.c - serial programming of the PE43711.  Timing (Table 7): FCLK <= 10 MHz (SPI2 runs at 8 MHz),
 * LE setup after the last clock >= 10 ns, LE pulse >= 30 ns: the GPIO writes are each longer than that. */
#include "pe43711.h"
#include "board.h"

uint8_t pe43711_word(uint8_t quarter_db)
{
    if (quarter_db > 127)
        quarter_db = 127;
    return quarter_db;                      /* D7 = 0 */
}

uint8_t pe43711_spi_byte(uint8_t quarter_db)
{
    uint8_t w = pe43711_word(quarter_db), r = 0;
    for (int i = 0; i < 8; i++)
        if (w & (1u << i))
            r |= (uint8_t)(0x80u >> i);    /* D0 goes out first */
    return r;
}

void pe43711_set(int ch, uint8_t quarter_db)
{
    uint8_t b = pe43711_spi_byte(quarter_db);
    out_pin_t le = ch ? PIN_ATTB_LE : PIN_ATTA_LE;
    hw_pin_write(le, 0);
    hw_spi_write(&b, 1);
    hw_pin_write(le, 1);
    hw_pin_write(le, 0);
}
