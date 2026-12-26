/* Are the block RAMs on the DCU's clock still what they should be?  (cores/memgate.py; README section 20) */
#ifndef MEMCHECK_H
#define MEMCHECK_H
#include <stdint.h>
struct memcheck { uint32_t table_bad, table_first, pat_bad[2], left; uint8_t has_table, has_pat[2]; };
void memcheck(int repair, struct memcheck *r);
#endif
