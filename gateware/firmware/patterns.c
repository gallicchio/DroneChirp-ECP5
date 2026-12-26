/* Patterns (cores/patplayer.py, tools/patlib.py).  A pattern of N bits travels as bytes, bit i in byte i / 8, bit
 * i % 8.  The lane's RAM holds words w = 0 .. K+1, K = N / 40, word w bit b = P[(40 w + b) mod N]: the pattern's
 * periodic extension, so that the player can take any 40-bit window with one read a cycle. */
#include <string.h>
#include "patterns.h"
#include "dc_crc32.h"
#include "hw.h"
#include "proto.h"
#include "safety.h"

struct pat_lane pat[2];
static uint32_t staged[2];

static uint8_t *stage(int lane) { return hw_stage() + (uint32_t)lane * (hw_stage_size() / 2); }

uint32_t pat_max_bits(void)
{
	uint32_t ram = 40u * (hw_pattern_depth() - 2) + 39;
	uint32_t buf = (hw_stage_size() / 2) * 8;
	return ram < buf ? ram : buf;
}

int pat_begin(int lane, uint32_t nbits, uint32_t p0)
{
	if (lane < 0 || lane > 1 || nbits < 40 || p0 >= nbits)
		return ST_BAD_ARG;
	if (nbits > pat_max_bits())
		return ST_TOO_LONG;
	pat[lane].nbits = nbits;
	pat[lane].p0 = p0;
	pat[lane].loaded = 0;
	staged[lane] = 0;
	memset(stage(lane), 0, (nbits + 7) / 8);
	return ST_OK;
}

int pat_data(int lane, uint32_t offset, const uint8_t *data, uint32_t n)
{
	if (lane < 0 || lane > 1 || pat[lane].nbits == 0)
		return ST_BAD_ARG;
	if (offset + n > (pat[lane].nbits + 7) / 8)
		return ST_TOO_LONG;
	memcpy(stage(lane) + offset, data, n);
	if (offset + n > staged[lane])
		staged[lane] = offset + n;
	return ST_OK;
}

static int bit_at(const uint8_t *b, uint32_t i) { return (b[i >> 3] >> (i & 7)) & 1; }

/* the RAM's next word (the periodic extension), from bit *idx of an n-bit pattern on */
static uint64_t next_word(const uint8_t *b, uint32_t n, uint32_t *idx)
{
	uint64_t v = 0;
	for (int bit = 0; bit < 40; bit++) {
		if (bit_at(b, *idx))
			v |= (uint64_t)1 << bit;
		if (++*idx == n)
			*idx = 0;
	}
	return v;
}

/* a loaded pattern's RAM against its copy in the SDRAM; repair writes the words that differ (also while it plays) */
uint32_t pat_compare(int lane, int repair)
{
	uint32_t idx = 0, bad = 0;
	for (uint32_t w = 0; w < pat[lane].k + 2; w++) {
		uint64_t v = next_word(stage(lane), pat[lane].nbits, &idx);
		if (hw_pat_read(lane, w) == v)
			continue;
		bad++;
		if (repair)
			hw_pat_write(lane, w, v);
	}
	return bad;
}

static int load_ram(int lane, struct pat_result *res)
{
	const uint8_t *b = stage(lane);
	uint32_t n = pat[lane].nbits, k = n / 40, r = n % 40;
	uint32_t words = k + 2, errors;
	if (words > hw_pattern_depth())
		return ST_TOO_LONG;
	hw_stop();                                  /* never rewrite a RAM that is playing */
	uint32_t idx = 0;
	for (uint32_t w = 0; w < words; w++)
		hw_pat_write(lane, w, next_word(b, n, &idx));
	pat[lane].k = k;
	pat[lane].r = r;
	errors = pat_compare(lane, 0);              /* read back every word */
	hw_lane_length(lane, k, r);
	hw_lane_start(lane, pat[lane].p0 / 40, pat[lane].p0 % 40);
	pat[lane].loaded = errors == 0;
	res->k = k; res->r = r; res->words = words; res->verify_errors = errors; res->nbits = n;
	return errors ? ST_VERIFY_ERROR : ST_OK;
}

int pat_commit(int lane, uint32_t crc32, struct pat_result *res)
{
	if (lane < 0 || lane > 1 || pat[lane].nbits == 0)
		return ST_BAD_ARG;
	uint32_t nbytes = (pat[lane].nbits + 7) / 8;
	uint32_t c = dc_crc32(0, stage(lane), nbytes);
	if (c != crc32)
		return ST_CRC_ERROR;
	pat[lane].crc32 = c;
	return load_ram(lane, res);
}

int pat_set_phase(int lane, uint32_t p0)
{
	if (lane < 0 || lane > 1 || !pat[lane].loaded || p0 >= pat[lane].nbits)
		return ST_BAD_ARG;
	pat[lane].p0 = p0;
	hw_lane_start(lane, p0 / 40, p0 % 40);
	return ST_OK;
}

/* from "patterns" up to the golden region (soc.py FLASH): 176 slots; hw_flash_erase/write refuse the golden region
 * as well (safety.c flash_writable) */
unsigned pat_slots(void) { return flash_pattern_slots(); }

struct slot_hdr { uint32_t magic, nbits, crc32, reserved; };

int pat_save(int lane, unsigned slot)
{
	if (lane < 0 || lane > 1 || !pat[lane].nbits || slot >= pat_slots())
		return ST_BAD_ARG;
	uint32_t nbytes = (pat[lane].nbits + 7) / 8;
	if (nbytes + sizeof(struct slot_hdr) > PAT_SLOT_SIZE)
		return ST_TOO_LONG;
	uint32_t off = hw_flash_offset("patterns") + slot * PAT_SLOT_SIZE;
	struct slot_hdr h = {PAT_SLOT_MAGIC, pat[lane].nbits, dc_crc32(0, stage(lane), nbytes), 0};
	if (hw_flash_erase(off, PAT_SLOT_SIZE) || hw_flash_write(off, &h, sizeof(h)) ||
	    hw_flash_write(off + sizeof(h), stage(lane), nbytes))
		return ST_FLASH_ERROR;
	return ST_OK;
}

int pat_slot_info(unsigned slot, uint32_t *nbits, uint32_t *crc)
{
	struct slot_hdr h;
	if (slot >= pat_slots())
		return ST_BAD_ARG;
	hw_flash_read(hw_flash_offset("patterns") + slot * PAT_SLOT_SIZE, &h, sizeof(h));
	if (h.magic != PAT_SLOT_MAGIC || h.nbits < 40 || h.nbits > pat_max_bits())
		return ST_BAD_ARG;
	*nbits = h.nbits;
	*crc = h.crc32;
	return ST_OK;
}

int pat_from_flash(int lane, unsigned slot, uint32_t p0, struct pat_result *res)
{
	uint32_t nbits, crc;
	int st = pat_slot_info(slot, &nbits, &crc);
	if (st)
		return st;
	if ((st = pat_begin(lane, nbits, p0 < nbits ? p0 : 0)))
		return st;
	hw_flash_read(hw_flash_offset("patterns") + slot * PAT_SLOT_SIZE + sizeof(struct slot_hdr), stage(lane),
	              (nbits + 7) / 8);
	return pat_commit(lane, crc, res);
}
