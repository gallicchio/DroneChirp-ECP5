/* sensbus.c - one I2C2 transaction at a time between tmp117.c and monitor.c (sensbus.h). */
#include "sensbus.h"
#include "board.h"

static int owner;
static uint32_t t_start, taken;

void sb_init(void) { owner = SB_NONE; taken = 0; }
uint32_t sb_taken_count(void) { return taken; }

int sb_owner(void) { return owner; }

int sb_start(int who, uint8_t addr7, const uint8_t *w, uint8_t wn, uint8_t *r, uint8_t rn, uint32_t now)
{
    if (owner != SB_NONE && owner != who) {
        taken++;
        return SB_TAKEN;
    }
    if (hw_i2c2_start(addr7, w, wn, r, rn) != 0) {
        owner = SB_NONE;
        return SB_REFUSED;
    }
    owner = who;
    t_start = now;
    return SB_STARTED;
}

int sb_poll(int who, uint32_t now)
{
    if (owner != who)
        return I2CM_ERR;                        /* nothing of the caller's in flight */
    int r = hw_i2c2_poll();
    if (r == I2CM_BUSY && now - t_start > SB_TIMEOUT_MS)
        r = I2CM_ERR;                           /* stuck: the hardware layer resets the bus on its next start */
    if (r != I2CM_BUSY)
        owner = SB_NONE;
    return r;
}
