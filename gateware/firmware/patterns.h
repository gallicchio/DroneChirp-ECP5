/* Patterns: staging from UDP or flash, packing into a lane's RAM, flash slots. */
#ifndef PATTERNS_H
#define PATTERNS_H
#include <stdint.h>

#define PAT_SLOT_SIZE  0x10000u      /* 64 kB a slot: 16-byte header + up to 65,520 bytes (524,160 bits) */
#define PAT_SLOT_MAGIC 0x54504344u   /* "DCPT" */

struct pat_lane {
	uint32_t nbits, p0, k, r;
	uint32_t crc32;                  /* of the staged bytes */
	uint8_t loaded;
};
extern struct pat_lane pat[2];

struct pat_result { uint32_t k, r, words, verify_errors, nbits; };

int pat_begin(int lane, uint32_t nbits, uint32_t p0);          /* 0 or a ST_ code */
int pat_data(int lane, uint32_t offset, const uint8_t *data, uint32_t n);
int pat_commit(int lane, uint32_t crc32, struct pat_result *res); /* packs, writes, reads back */
uint32_t pat_compare(int lane, int repair);                    /* RAM against the staged copy: words that differ; repair writes them */
int pat_save(int lane, unsigned slot);
int pat_from_flash(int lane, unsigned slot, uint32_t p0, struct pat_result *res);
int pat_set_phase(int lane, uint32_t p0);
unsigned pat_slots(void);
int pat_slot_info(unsigned slot, uint32_t *nbits, uint32_t *crc);
uint32_t pat_max_bits(void);
#endif
