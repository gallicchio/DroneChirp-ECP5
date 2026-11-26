/* board_freq.h - DroneChirp-ECP5's PLL plan, as the tests expect it (PLAN.md 3.1; tools/lmx2572_regs.py) */
#ifndef BOARD_FREQ_H
#define BOARD_FREQ_H
#define BOARD_FVCO 5.0e9            /* RFoutA = VCO: the flip-flops' and samplers' clock */
#define BOARD_FOUTB 312.5e6         /* RFoutB = CHDIV 16: the ECP5 DCU refclk (x16 = 5 Gb/s) */
#define BOARD_FVCO_HZ 5000000000ull
#define BOARD_OUTB_MUX 0            /* channel divider */
#define BOARD_CHDIV_CODE 5          /* divide by 16 */
#endif
