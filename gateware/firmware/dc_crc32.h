/* CRC-32 (IEEE 802.3, reflected, as zlib.crc32 and binascii.crc32 compute it). */
#ifndef DC_CRC32_H
#define DC_CRC32_H
#include <stdint.h>
#include <stddef.h>
uint32_t dc_crc32(uint32_t crc, const void *data, size_t n);
#endif
