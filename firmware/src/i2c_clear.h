/* i2c_clear.h - frees an I2C bus on which a part holds SDA low.
 *
 * A reset of the pMCU alone (the watchdog, the debugger, a new program) can fall into the middle of a read.  The part
 * that was sending keeps its bit on SDA until SCL falls again, and no START is possible: every sensor on the bus is
 * lost until the power goes.  Resetting the I2C peripheral does not help.  By their data sheets the TMP117, TMP1075 and
 * ADS112C04 let go by themselves (a bus timeout of 14-40 ms); the sheets of the ADS7128 and the BME688 name none.
 *
 * SCL is clocked only while SDA is held low (a part that waits as a receiver is not fed bits), nine times at most, then
 * a START and a STOP put every part's logic back to idle.  Header only: target/hw_stm32.c gives it the pins,
 * test/test_monitor.c a model of a part that is stuck. */
#ifndef I2C_CLEAR_H
#define I2C_CLEAR_H

typedef struct {
    void (*scl)(int level);         /* open drain: 1 lets the line go */
    void (*sda)(int level);
    int (*sda_in)(void);
    void (*half_bit)(void);         /* 5 us at 100 kHz */
} i2c_lines_t;

/* 1: SDA is high, the bus is free; 0: something still holds it */
static inline int i2c_clear(const i2c_lines_t *io)
{
    io->sda(1);
    io->scl(1);
    io->half_bit();
    if (io->sda_in())
        return 1;
    for (int k = 0; k < 9 && !io->sda_in(); k++) {
        io->scl(0);
        io->half_bit();
        io->scl(1);
        io->half_bit();
    }
    if (!io->sda_in())
        return 0;
    io->sda(0);                     /* START */
    io->half_bit();
    io->sda(1);                     /* STOP */
    io->half_bit();
    return io->sda_in();
}
#endif
