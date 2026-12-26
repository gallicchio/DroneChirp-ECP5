/* The DDC's NCO tables come with the bitstream: nothing else ever writes them, so a damaged entry would spoil every DDC
 * capture until the FPGA is loaded again.  They have a port on the CPU's clock: compare them with the same table here, and
 * write a wrong entry again.  The patterns likewise, against the copy they were loaded from (patterns.c). */
#include <string.h>
#include "memcheck.h"
#include "nco_table.h"
#include "patterns.h"
#include "hw.h"

static uint32_t tables(int repair, uint32_t *first)
{
	uint32_t bad = 0;
	for (uint32_t k = 0; k < 1024; k++) {
		if (hw_nco_read(k) == nco_entry(k))
			continue;
		if (!bad++ && first)
			*first = k;
		if (repair)
			hw_nco_write(k, nco_entry(k));
	}
	return bad;
}

void memcheck(int repair, struct memcheck *r)
{
	memset(r, 0, sizeof(*r));
	r->table_first = 0xffff;
	r->has_table = hw_nco_built();
	if (r->has_table) {
		r->table_bad = tables(repair, &r->table_first);
		r->left += repair ? tables(0, NULL) : r->table_bad;
	}
	for (int ln = 0; ln < 2; ln++) {
		r->has_pat[ln] = pat[ln].loaded;
		if (!r->has_pat[ln])
			continue;
		r->pat_bad[ln] = pat_compare(ln, repair);
		r->left += repair ? pat_compare(ln, 0) : r->pat_bad[ln];
	}
	if (repair && !r->left)
		hw_mem_suspect_clear();
}
