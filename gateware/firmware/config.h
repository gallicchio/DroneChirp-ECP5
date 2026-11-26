/* The configuration record in the SPI flash (FLASH_CONFIG_OFFSET; layout: tools/proto.py CONFIG). */
#ifndef CONFIG_H
#define CONFIG_H
#include "proto.h"
extern struct dc_config cfg;
void config_defaults(struct dc_config *c);
int config_load(void);          /* 0: from flash; 1: defaults (flash empty or bad CRC) */
int config_save(void);
int config_valid(const struct dc_config *c);
void config_seal(struct dc_config *c);
#endif
