/* lmx2572.h - the LMX2572 PLL: power-up, programming (section 7.5.1), lock watch, SYSREF delay. */
#ifndef LMX2572_H
#define LMX2572_H
#include <stdint.h>

typedef enum {
    PLL_OFF,            /* CE low, SPI parked: +3V3_PLL not (yet) taken as up */
    PLL_CE_WAIT,        /* CE high, waiting for the internal LDOs (7.5.1.1 step 3) */
    PLL_WAIT_LOCK,      /* programmed, VCO calibrating / loop settling */
    PLL_SYSREF_WAIT,    /* locked, SysRefReq about to rise */
    PLL_RUNNING,        /* locked, SYSREF running */
    PLL_UNLOCKED,       /* lost lock after running; re-program if it does not come back */
    PLL_RETRY_WAIT      /* no lock: waiting before the next attempt */
} pll_state_t;

void pll_init(void);
/* now_ms: hw_millis(); rail_ok: +3V3_PLL taken as up (app.c: +5V in range for LDO_SETTLE_MS; it is not measured). */
void pll_poll(uint32_t now_ms, int rail_ok);
/* program for ref_hz (one of the plans); autodetect: on no lock, try the other plans in turn */
void pll_request(uint32_t ref_hz, int autodetect);
int pll_has_plan(uint32_t ref_hz);
void pll_set_sysref_delay(uint16_t step);
void pll_sync_pulse(void);

int pll_locked(void);           /* lock detect, debounced */
int pll_ready(void);            /* locked at least once since the last programming, SYSREF started */
uint32_t pll_ref_hz(void);      /* the plan in use */
uint16_t pll_lock_losses(void);
pll_state_t pll_state(void);
int pll_plan_index(void);
uint32_t pll_program_count(void);

/* Table 140 mapping and the R73/R74 data words for a SYSREF delay step 0-200 */
void lmx2572_delay_dacs(uint16_t step, uint8_t dac[4]);
void lmx2572_delay_regs(uint16_t step, uint16_t *r73, uint16_t *r74);

#endif
