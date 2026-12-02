/* The first-bitstream safety items that the SoC and the PC model share (docs/RECOVERY.md, INTERFACES.md 7):
 *   - the flash map's guard: what the firmware may erase or program, [firmware, golden);
 *   - the golden region's block protection in the W25Q128JV itself: SR1 = SRP 0, SEC 0, TB 0, BP2:0 = 100 with
 *     SR2's CMP 0 protects E00000h-FFFFFFh (its data sheet 7.1.8), set at boot only if it differs (a non-volatile
 *     write wears the register), never SRL (JTAG must be able to unprotect: openFPGALoader --unprotect-flash), never
 *     SR2's QE (the quad reads need it);
 *   - the watchdog's kicks from the main loop. */
#ifndef SAFETY_H
#define SAFETY_H
#include <stdint.h>

#define FLASH_SIZE_BYTES 0x1000000u

/* 1 if [off, off + n) lies inside [firmware, golden): what hw_flash_erase/hw_flash_write may touch.  n = 0, a range
 * that wraps, the bitstream below and the golden region above are all refused. */
int flash_writable(uint32_t off, uint32_t n);
unsigned flash_pattern_slots(void);                 /* the 64 kB slots from "patterns" up to "golden": 176 */

/* SR1's bits */
#define SR1_BUSY 0x01
#define SR1_WEL  0x02
#define SR1_BP   0x1C                                /* BP2:0 at [4:2] */
#define SR1_TB   0x20
#define SR1_SEC  0x40
#define SR1_SRP  0x80
#define SR1_WRITABLE 0xFC
#define SR1_WANT 0x10                                /* BP2:0 = 100, TB = SEC = SRP = 0: the top 2 MB */
/* SR2's */
#define SR2_SRL  0x01
#define SR2_QE   0x02
#define SR2_CMP  0x40
/* SR3's */
#define SR3_WPS  0x04

/* tools/proto.py FLASH_PROT_STATES and FLASH_PROBLEMS */
enum { FP_NOT_READ = 0, FP_WAS_SET = 1, FP_WRITTEN = 2, FP_FAILED = 3, FP_LOCKED = 4, FP_NO_FLASH = 5, FP_WRONG = 6 };
#define FPP_CMP  0x01
#define FPP_WPS  0x02
#define FPP_NOQE 0x04
#define FPP_SRL  0x08
#define FPP_READ 0x10
struct flash_prot {
	uint8_t sr1, sr2, sr3;            /* as read last (after any write) */
	uint8_t state;                    /* FP_* */
	uint8_t problems;                 /* FPP_* */
	uint32_t writes;                  /* status-register writes made since power-up (each one wears the register) */
};
/* Read the three registers; with apply, write SR1 (and clear SR2's CMP, QE and the OTP bits kept as read) only if
 * they differ from the wanted protection, then read them back.  Returns the state. */
int flash_protect(int apply, struct flash_prot *out);
const struct flash_prot *flash_prot_boot(void);     /* the result at boot (the first call) */

/* the watchdog: a lease every 100 ms at most (main loop, long loops) */
void wdt_service(void);
#endif
