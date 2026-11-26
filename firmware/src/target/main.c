/* main.c - DroneChirp-ECP5 pMCU firmware (STM32G071CBU6). */
#include "board.h"
#include "app.h"

int main(void)
{
    hw_init();
    app_init();
    for (;;)
        app_poll();
}
