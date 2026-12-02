/* The pMCU's recovery through its ROM bootloader (docs/RECOVERY.md, INTERFACES.md 7): an STM32 I2C bootloader client
 * (ST AN4221, "I2C protocol used in the STM32 bootloader"; AN2606 48 for the STM32G07x: I2C1 on PB6/PB7, the FPGA's
 * own PMCU_SCL/SDA, at 7-bit 0x51, protocol V1.2 with the no-stretch commands), the ways in and out, and a pMCU image
 * staged from UDP or kept in the flash ("pmcu", and the read-only "golden_pmcu" in the golden region). */
#ifndef RECOVER_H
#define RECOVER_H
#include <stdint.h>

#define BL_I2C_ADDR    0x51
#define BL_ACK         0x79
#define BL_NACK        0x1F
#define BL_BUSY        0x76           /* the no-stretch commands' "still working" */
#define BL_FLASH_BASE  0x08000000u
#define BL_PAGE        2048u
#define BL_PAGES       64u            /* the G071CB's 128 kB */
#define BL_CAL_PAGE    63u            /* 0x0801F800: the pMCU's CAL block (its linker script): never erased here */
#define BL_PID_G07X    0x460          /* AN2606 Table 3 */
#define BL_GET_GUESS   18             /* N of Get on the G07x's I2C protocol V1.2 (read N + 2 bytes in one frame) */

#define PMCU_IMG_MAX   (BL_CAL_PAGE * BL_PAGE)   /* 126 kB */
#define PMCU_IMG_MAGIC 0x4D504344u    /* "DCPM" */
#define PMCU_IMG_HDR   0x100u         /* the header's room before the image in a flash region */
struct pmcu_img_hdr {                 /* at the region's start: magic, the image's size and CRC-32 (tools/proto.py's) */
	uint32_t magic, size, crc32, reserved;
};

struct bl_info {
	uint8_t version, ncmds;           /* Get: the protocol version (0x12 = V1.2) and the commands it lists */
	uint8_t cmds[32];
	uint16_t pid;                     /* Get ID */
	uint8_t cmd_write, cmd_erase;     /* 0x32 / 0x45 (no-stretch) where listed, else 0x31 / 0x44 */
};
int bl_probe(struct bl_info *i);      /* Get and Get ID: ST_OK if the bootloader answers */
int bl_read_mem(uint32_t addr, uint8_t *buf, unsigned n);              /* 1-256 bytes */
int bl_write_mem(const struct bl_info *i, uint32_t addr, const uint8_t *buf, unsigned n);  /* 8-256, n and addr % 8 */
int bl_erase_pages(const struct bl_info *i, unsigned first, unsigned count);   /* refuses BL_CAL_PAGE */
int bl_go(uint32_t addr);

/* methods, as reported (tools/proto.py RECOVER_METHODS) */
enum { RM_ALREADY = 0, RM_KEY = 1, RM_PIN = 2, RM_RESET = 3, RM_GO = 4, RM_RESET_GO = 5 };
#define RS_BL      0x01               /* state: the bootloader answered */
#define RS_APP     0x02               /* the pMCU's firmware answered (cfg.pmcu_addr) */
#define RS_BOOTOPT 0x04               /* BOOT_OPT was read */
#define RF_NO_VERIFY 0x01             /* recover_flash flags */
#define RF_STAY      0x02
#define RF_FORCE     0x04
struct recover_result {
	uint8_t state, method, bl_version, ncmds;
	uint16_t pid, boot_opt;
	uint32_t bytes;
	uint16_t pages, errors, app_version;
};
int recover_probe(struct recover_result *r);                 /* who answers; no reset */
int recover_enter(unsigned method, struct recover_result *r); /* 0 auto, 1 BOOT_KEY, 2 the pin */
int recover_exit(unsigned method, struct recover_result *r);  /* 0 PMCU_NRST (then Go if still in the ROM), 1 Go */
int recover_flash(unsigned source, unsigned flags, struct recover_result *r);   /* 0 staged, 1 "pmcu", 2 "golden_pmcu" */

/* the staged image (hw_pmcu_stage(), from UDP) and the flash copies */
struct pmcu_img { uint32_t size, crc; };                     /* size 0: none valid */
int pmcu_img_begin(uint32_t size);
int pmcu_img_data(uint32_t off, const uint8_t *d, uint32_t n);
int pmcu_img_commit(uint32_t crc, int save);                 /* save: to the flash's "pmcu" region too */
void pmcu_img_info(struct pmcu_img *staged, struct pmcu_img *flash, struct pmcu_img *golden);
#endif
