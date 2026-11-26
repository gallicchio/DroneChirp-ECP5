/* pe43711.h - the two PE43711 step attenuators in serial mode (pSemi DOC-84940-8.01). */
#ifndef PE43711_H
#define PE43711_H
#include <stdint.h>

/* The attenuation word (Table 5): D7 = 0, D6..D0 = 4 x dB (0.25 dB LSB, 0-127). */
uint8_t pe43711_word(uint8_t quarter_db);
/* The byte to put on SPI2 (sent MSB first) so the device sees the word LSB first: "Serial data is clocked in LSB
 * first" (p.8) and Figure 2 ("LSB (first in)", "MSB (last in)"). */
uint8_t pe43711_spi_byte(uint8_t quarter_db);
/* Shift the word in with LE low, then pulse LE high and low (Table 6, Figure 3).  ch 0 = A (PD2), 1 = B (PB3). */
void pe43711_set(int ch, uint8_t quarter_db);

#endif
