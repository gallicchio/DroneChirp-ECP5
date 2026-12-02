/* regs.h - the board's registers at sub-address 0x4000 + offset (docs/INTERFACES.md 3; the pod's map,
 * docs/INTERFACES_POD.md 3.2 and 3.6, where it applies), little-endian.  Offsets 0x000-0x0FF are the pod's map, CAL
 * at 0x80-0xFF included; 0x100-0x1FF is DroneChirp-ECP5's block (power source, USB-C, the new rails), all read-only.
 * Offsets marked PROPOSED came from the pod's firmware (README.md lists them). */
#ifndef REGS_H
#define REGS_H
#include <stdint.h>

#define REGS_SIZE           0x200   /* sub-addresses 0x4000-0x41FF */

#define REG_ID              0x00    /* 32 R   0x44434852 "DCHR" */
#define REG_VERSION         0x04    /* 16 R   major << 8 | minor */
#define REG_STATUS          0x06    /* 16 R */
#define REG_CONTROL         0x08    /* 16 RW */
#define REG_REF_HZ          0x0A    /* 32 RW  10/25/50/100/125 MHz (125 the default, the drone's GPSDO); writing re-programs the PLL */
#define REG_SYSREF_DELAY    0x0E    /* 16 RW  0-200 (the pod's SYSREF delay; on this board RFoutB is CHDIV 16 and the
                                     *         FPGA's MC100EP196B aligns the data, so it has no effect on the clocks) */
#define REG_ATTEN_A         0x10    /* 16 RW  0-127, 0.25 dB */
#define REG_ATTEN_B         0x12    /* 16 RW */
#define REG_SETPOINT        0x14    /* 16 RW  0.01 C: the zone's set point, SETPOINT_MIN_C100..MAX_C100 (25.00-70.00 C;
                                     *         config.h).  At power-up the stored one (CAL_SETPOINT), else 65.00.  A write
                                     *         is taken only with CONTROL[0] clear, and restarts the warm-up */
#define REG_HEATER_MAX_MW   0x16    /* 16 RW  the host's limit on the four groups' total (the power source may cap it
                                     *         further: REG_HEATER_CAP_MW) */
#define REG_HEATER_GAIN_PCT 0x18    /* 16 RW  scales every loop's Kp and Ki, 10-400 %, default 100 */
#define REG_ALERT_LATCH     0x1A    /* 16 RW1C the alert events, STATUS bit positions: what ALERT_N showed until the pin
                                     *         went (2026-11-27); the FPGA polls it, with STATUS, and clears it */
#define REG_RESET_CAUSE     0x1C    /* 16 R   RESET_CAUSE_* of the last reset */
#define REG_BOOT_KEY        0x1E    /* 16 W   a command key: 0xB007 resets into the STM32's system bootloader; 0x0D06
                                     *         stops kicking the watchdog, which resets the chip 500 ms later (outputs,
                                     *         heaters and the arm line made safe first: the bring-up's watchdog test);
                                     *         0x1DE7 flashes the LEDs for IDENTIFY_MS (which board is which).  Any other
                                     *         value counts in BAD_WRITES */
#define REG_TEMP            0x20    /* 4 x 16 R, 0.01 C (signed): loops 1-4's sensors (U505-U508) */
#define REG_HEATER_MW       0x28    /* 4 x 16 R, commanded */
#define REG_DET_A           0x30    /* 16 R, 0.01 dBm (signed): the level at channel A's ADL5904 (the line's is 14.6 dB
                                     *         more: config.h) */
#define REG_DET_B           0x32
#define REG_RAIL            0x34    /* 6 x 16 R, mV: +5V, +3V3_PLL, +3V3_RF, +2V5_CML, +3V3, (0).  [0] and [4] are the
                                     *         board's whole +5V and +3V3 (U411), [1]-[3] U410's; [0], [3] and [4] fall
                                     *         back to the pMCU's ADC.  Slot 5 was the pod's VIO: reserved, reads 0 */
#define RAIL_SLOTS          6
#define REG_UPTIME_S        0x40    /* 32 R */
#define REG_PPS_COUNT       0x44    /* 32 R: PPS_GPSDO's rising edges (TIM2 CH1 on PA15) */
#define REG_LOCK_LOSSES     0x48    /* 16 R */
#define REG_HEATER_MA       0x4A    /* 3 x 16 R: measured heater currents, groups 1-3 (FAULTS follows) */
#define REG_FAULTS          0x50    /* 16 R   FAULT_* below */
#define REG_BAD_WRITES      0x52    /* 16 R   writes rejected or ignored */
#define REG_PLL_STATE       0x54    /* 16 R   state | plan index << 8 */
#define REG_REF_FILT        0x56    /* 16 RW  [0] FILTA as driven; [1] FILTB, always 1 (strapped high on the board: a
                                     *         written bit 1 is ignored, not counted); [15] 1 = drive [0] as written,
                                     *         0 = automatic from REF_HZ */
#define REG_TMP117_EEPROM   0x58    /* 16 R   the boot-time EEPROM check, 4 bits a sensor (sensor k at bits 4k+3..4k):
                                     *         0 not yet checked, 1 already right, 2 programmed and verified, 3
                                     *         programming failed, 4 no answer */
#define REG_BAND            0x5A    /* 16 RW  [1:0] channel A's row, [3:2] channel B's (BAND_ROW_A ...); power-on 0x000E
                                     *         (BAND_DEFAULT).  [15:4] read 0: a write setting any of them still takes
                                     *         [3:0] and counts in BAD_WRITES, as CONTROL does */
#define REG_BAND_DRIVEN     0x5C    /* 16 R   BAND's layout: the rows V1/V2 now select */
#define REG_HEATER_MA3      0x5E    /* 16 R   group 4's measured current, mA */
/* telemetry: MON_NA (8000h) where the chip is missing or failed */
#define REG_RAIL_MA         0x60    /* 5 x 16 R (signed) mA, RAIL's order: +5V (U411 ch1, without the heaters), +3V3_PLL,
                                     *         +3V3_RF, +2V5_CML (U410 ch1-3), +3V3 (U411 ch2) */
#define REG_GNSS_MV         0x6A    /* 16 R (signed) mV: +2V8_GNSS, the GNSS LNAs' rail (U411 ch3 bus voltage) */
#define REG_POWER_IN_MW     0x6C    /* 16 R   mW: the board's input power, the drone's (INA226) plus USB's (U1309 ch1),
                                     *         each V x I; 8000h only when neither chip answers */
#define REG_TEMP_X          0x6E    /* 4 x 16 R (signed) 0.01 C: TMP1075 U510-U513 */
#define REG_GNSS_MA         0x76    /* 16 R (signed) mA: +2V8_GNSS's current (U411 ch3, 50 mohm: 0.8 mA LSB) */
#define REG_BOOT_OPT        0x78    /* 16 R   the boot strap's option bits and what the firmware did about them (config.h
                                     *         "the boot strap"): [0] nBOOT_SEL (1: the BOOT0 pin is ignored, the
                                     *         factory's state; 0: PMCU_BOOT0 works), [1] nBOOT1, [2] nBOOT0, [3] the
                                     *         BOOT0 pin now, [7:4] BOOT_OPT_* below, [8] the option bytes did not load
                                     *         at the last reset (OPTVERR), [12] HEAT_ARM as driven (rp14), [13] WDT_EN
                                     *         as driven (rp15) */
#define MON_NA              0x8000u
#define REG_HEAT_STATE      0x7A    /* 16 R   the heaters' state beyond STATUS (HS_* below) */
#define HS_ARMED            (1u << 0)   /* HEAT_ARM is high: the heaters can run (always 1 on a board without the line) */
#define HS_AUTOSTART        (1u << 1)   /* the stored flag (CAL_HEAT_AUTO) is set: CONTROL[1] is 1 at power-up */
#define HS_AT_LIMIT         (1u << 2)   /* a loop at its floor or its limit, or the total at the cap, for 10 s: the set
                                         * point does not suit the air (config.h) */
#define HS_READY            (1u << 3)   /* "ready to map": in the band and the heaters' total steady (config.h); its
                                         * grade is HS_GRADE() */
#define HS_CAL_MISMATCH     (1u << 4)   /* the set point is more than 0.10 C from the one the calibration was taken at
                                         * (CAL_AT_SETPOINT), or the CAL block records none */
#define HS_CAL_UNTAGGED     (1u << 5)   /* the CAL block records no set point for its calibration */
#define HS_NOT_ARMED        (1u << 6)   /* rp14: FAULTS[8] (FAULT_NOT_ARMED) here as well, where the pod has it (its
                                         * FAULTS[8] is R_GA's) */
#define HS_PARKED           (1u << 7)   /* parked (docs/BRINGUP.md): TX_EN low, CONTROL[0] and [1] clear, both attenuators
                                         * at 127 (31.75 dB).  (S_RX_SEL and S_GNSS_EN, the rest of it, the pMCU cannot
                                         * see.)  The same bit on both boards */
#define HS_GRADE(v)         (((v) >> 8) & 3u)   /* [9:8]: 0 not ready; 1 the level within 10^-3 of its end value; 2
                                                 * 3 x 10^-4; 3 10^-4 */
#define HS_STUCK(k)         (1u << (12 + (k)))  /* [15:12] the stuck-loop trip (config.h HEATER_STUCK_*), group k: its
                                                 * current ran above its command or its design current; HEAT_ARM
                                                 * dropped (rp13: every PWM zeroed) until a reset.  The same on the pod */
#define HS_STUCK_ANY        0xF000u
#define BOOT_OPT_NBOOT_SEL  (1u << 0)
#define BOOT_OPT_NBOOT1     (1u << 1)
#define BOOT_OPT_NBOOT0     (1u << 2)
#define BOOT_OPT_PIN        (1u << 3)
#define BOOT_OPT_STATE(v)   (((v) >> 4) & 0xFu)
#define BOOT_OPT_VERR       (1u << 8)
#define BOOT_OPT_HEAT_ARM   (1u << 12)
#define BOOT_OPT_WDT_EN     (1u << 13)
enum {
    BOOT_OPT_READY = 0,     /* nBOOT_SEL is 0: nothing to do */
    BOOT_OPT_WAITING = 1,   /* nBOOT_SEL is 1 and the write waits for its conditions (the FPGA must not reset the pMCU) */
    BOOT_OPT_DONE = 2,      /* written in this power-up, and loaded: nBOOT_SEL is 0 */
    BOOT_OPT_FAILED = 3,    /* written in this power-up, and nBOOT_SEL still reads 1: not tried again until power-off */
    BOOT_OPT_REFUSED = 4,   /* not written: the BOOT0 pin is high, nBOOT1 is 0, or the option bytes did not load */
};
#define REG_HEATER_MA_K(k)  ((uint16_t)((k) < 3 ? REG_HEATER_MA + 2 * (k) : REG_HEATER_MA3))
#define REG_CAL             0x80    /* 128 RW per-board calibration (layout below), kept in flash */

/* ---- DroneChirp-ECP5's block (0x100-0x1FF, read-only; docs/INTERFACES.md 3.1) -------------------------------------- */
#define REG_POWER_SOURCE    0x100   /* 16 R   SRC_*: 0 not yet known (no telemetry yet; heaters held off), 1 USB-C only,
                                     *         2 the drone */
#define REG_USB_CC          0x102   /* 16 R   [1:0] the source's advertisement, CC_*: 0 none, 1 default USB, 2 1.5 A,
                                     *         3 3.0 A; [2] it is on CC2 (the higher of the two lines) */
#define REG_HEATER_CAP_MW   0x104   /* 16 R   the heaters' total limit in effect: min(HEATER_MAX_MW, SOURCE_CAP_MW) */
#define REG_SOURCE_CAP_MW   0x106   /* 16 R   what the power source allows: on the drone F1301's input-current cap (9000
                                     *         at most; config.h "F1301"), and with USB-C attached too, no more than
                                     *         (2.7 A - +5V's current) x 4.6 V; on USB-C at 3.0 A the limiter's cap; 0
                                     *         otherwise (and while the source is not yet known) */
#define REG_CC_MV           0x108   /* 2 x 16 R mV: MON_CC1, MON_CC2 (U1204, the ADS7128 at 0x10 by the USB-C, every
                                     *         SENS_CC_PERIOD_MS since 2026-11-27; the pMCU's PA0/PA1 before); 8000h
                                     *         while U1204 is not read, missing or failed */
#define REG_RAIL_BAD        0x10C   /* 16 R   which rail is out of range, held MON_BAD_CYCLES cycles either way: the
                                     *         bits RB_* below (STATUS[6] is their OR, with the ADC's check) */
#define REG_FAULTS2         0x10E   /* 16 R   FAULT2_*: the new telemetry chips missing or failed */
#define REG_RAILX_MV        0x110   /* 16 x 16 R (signed) mV, RAILX_* order: VIN (INA226 bus), VBUS_S, +1V2, +1V2_VCCA,
                                     *         +2V5, +5V_BUCK, +3V3_DLY, +2V5_SMP, +5V_HEAT, then reserved (0); each
                                     *         the bus voltage at IN-, the rail itself */
#define REG_RAILX_MA        0x130   /* 16 x 16 R (signed) mA, the same order: shunt voltage / shunt */
#define REG_HEAT_PWR_MW     0x150   /* 16 R   mW: the heaters' measured power, +5V_HEAT's V x I (INA226 0x46) */
enum { RAILX_VIN, RAILX_VBUS, RAILX_1V2, RAILX_VCCA, RAILX_2V5, RAILX_5V_BUCK, RAILX_3V3_DLY, RAILX_2V5_SMP,
       RAILX_5V_HEAT, RAILX_N };

/* RAIL_BAD bits: monitor.h's MRAIL_* order, then +2V8_GNSS and the ADC's own check */
#define RB_RAIL(r)       (1u << (r))
#define RB_GNSS          (1u << 14)   /* +2V8_GNSS out of range while it carries current (STATUS[15]) */
#define RB_ADC           (1u << 15)   /* the ADC's 5 ms check of +5V, +2V5_CML and +3V3 */

/* STATUS (INTERFACES_POD 3.2, 3.6; INTERFACES 3.1) */
#define ST_PLL_LOCKED    (1u << 0)
#define ST_REF_PRESENT   (1u << 1)
#define ST_SENS_ALARM    (1u << 2)    /* a slow-ADC reading outside its window: Vtune outside 0.4-2.8 V, or a detector's
                                       * level (sensors.h SENS_ALARM).  The pod's "VIO good" (this board has no VIO) */
#define ST_REFCLK_ON     (1u << 3)
#define ST_OUTPUTS_ON    (1u << 4)
#define ST_ZONE_OK       (1u << 5)
#define ST_RAIL_BAD      (1u << 6)
#define ST_OVERTEMP      (1u << 7)
#define ST_TX_EN         (1u << 8)
#define ST_WARMUP        (1u << 9)
#define ST_SENSOR_FAULT  (1u << 10)
#define ST_HEATER_FAULT  (1u << 11)
#define ST_THERM         (1u << 12)   /* THERM_N low, a TMP117 above 85 C: the heaters are cut in hardware */
#define ST_USB_LIMIT     (1u << 13)   /* the heaters are limited by the USB-C source (on USB alone: held off because the
                                       * source offers less than 3.0 A, or the limiter's cap is below what the loops ask).
                                       * The pod's rev A "-3V3 out of range"; reserved on its rev B */
#define ST_MON_FAULT     (1u << 14)   /* a telemetry chip missing or failed (FAULTS[15:10], FAULTS2, SENS_FAULTS) */
#define ST_GNSS_BAD      (1u << 15)   /* +2V8_GNSS outside 2.7-2.9 V while it carries more than 5 mA (the LNAs on) */

/* BAND and BAND_DRIVEN: a 2-bit code per channel, channel A in [1:0], B in [3:2]: the filter row (gen/bank.py ORDER) */
enum { BAND_ROW_A = 0, BAND_ROW_B = 1, BAND_ROW_C = 2, BAND_ROW_D = 3 };   /* 10-350, 200-1100, 900-1875, 200-1875 MHz */
#define BAND_CODE(v, ch) (((unsigned)(v) >> (2 * (ch))) & 3u)
#define BAND_PAIR(a, b)  ((uint16_t)((a) | ((b) << 2)))
#define BAND_WRITABLE    0x000Fu
#define BAND_DEFAULT     BAND_PAIR(BAND_ROW_C, BAND_ROW_D)   /* 0x000E: the pulls' state (A's lines up: row C; B's
                                                              * down: row D), both GNSS L1 stopped */

/* CONTROL */
#define CTL_OUTPUT_EN    (1u << 0)
#define CTL_HEATERS_ON   (1u << 1)
#define CTL_REFCLK_AUTO  (1u << 2)    /* 1: REFCLK and P2C_CLK run once the PLL is ready (the default); 0: held off.  The
                                       * pod's REFCLK also waited for VIO good */
#define CTL_PLL_REPROG   (1u << 3)    /* self-clearing */
#define CTL_PLL_SYNC     (1u << 4)    /* self-clearing */
/* CONTROL[8]-[11] were ALERT_N's masks.  The pin is gone (2026-11-27): kept, they say which optional events ALERT_LATCH
 * takes (it always takes AL_ALWAYS's), so the latch holds exactly what the pin showed.  A cleared bit also drops that
 * event from the latch at once */
#define CTL_ALERT_LOCK   (1u << 8)    /* ALERT_LATCH takes a lock loss (ST_PLL_LOCKED's position) */
#define CTL_ALERT_ZONE   (1u << 9)    /* ... a zone excursion (ST_ZONE_OK's) */
#define CTL_ALERT_USB    (1u << 10)   /* ... ST_USB_LIMIT */
#define CTL_ALERT_SENS   (1u << 11)   /* ... ST_SENS_ALARM */
#define CTL_ARM_FORCE    (1u << 12)   /* rp14: raise HEAT_ARM although a TMP117's cut-off limits could not be verified
                                       * (FAULTS[8]); without the arm line it is kept and does nothing */
#define CTL_WDT_EN       (1u << 13)   /* rp15: WDT_EN, the FPGA watchdog's enable (config.h): 1 arms it now, 0 disarms it
                                       * now; at power-up the stored flag CAL_WDT_ARM.  Without the line it is kept and
                                       * does nothing */
#define CTL_CAL_SAVE     (1u << 15)   /* self-clearing: write the CAL block to flash */
/* at power-up the heaters are off until commanded (the coordinator, 2026-12-01: a first power-up must be readable
 * on a bench supply), unless the stored flag CAL_HEAT_AUTO is set: then CONTROL starts as CONTROL_RUN */
#define CONTROL_DEFAULT  (CTL_REFCLK_AUTO | CTL_ALERT_LOCK | CTL_ALERT_ZONE | CTL_ALERT_USB | CTL_ALERT_SENS)
#define CONTROL_RUN      (CONTROL_DEFAULT | CTL_HEATERS_ON)
#define CONTROL_WRITABLE (CTL_OUTPUT_EN | CTL_HEATERS_ON | CTL_REFCLK_AUTO | CTL_PLL_REPROG | CTL_PLL_SYNC | \
                          CTL_ALERT_LOCK | CTL_ALERT_ZONE | CTL_ALERT_USB | CTL_ALERT_SENS | CTL_ARM_FORCE | \
                          CTL_WDT_EN | CTL_CAL_SAVE)

/* FAULTS */
#define FAULT_SENSOR(k)  (1u << (k))        /* TMP117 k failed (0-3) */
#define FAULT_HEATER(k)  (1u << (4 + (k)))  /* heater group k's current does not follow its command (0-3) */
#define FAULT_SENSORS    0x000Fu
#define FAULT_HEATERS    0x00F0u
#define FAULT_NOT_ARMED  (1u << 8)          /* rp14: the TMP117s' boot check is over and HEAT_ARM is still low, because a
                                             * sensor's cut-off limits could not be verified or none answers: no heater
                                             * can run (STATUS[11]).  It was the pod's "no valid R_GA"; 0 without the line */
#define FAULT_CAL        (1u << 9)          /* the flash CAL block was invalid at boot (defaults in use) */
#define FAULT_MON(k)     (1u << (10 + (k)))  /* telemetry chip k (monitor.h: U410, U411, U510-U513) missing or failed */
#define FAULT_MONS       0xFC00u
/* FAULTS2 (0x10E): the board's own telemetry chips */
#define FAULT2_U1309     (1u << 0)          /* INA3221 0x42: VBUS, +1V2, +1V2_VCCA */
#define FAULT2_U1310     (1u << 1)          /* INA3221 0x43: +2V5, +5V_BUCK, +3V3_DLY */
#define FAULT2_U1302     (1u << 2)          /* INA226 0x44: the drone input */
#define FAULT2_U1420     (1u << 3)          /* INA226 0x45: +2V5_SMP */
#define FAULT2_U1312     (1u << 4)          /* INA226 0x46: +5V_HEAT */
#define FAULT2_MONS      0x001Fu

/* CAL block (offsets from REG_CAL) */
#define CAL_MAGIC_OFF        0x00   /* 0xCA1B */
#define CAL_DET_INTERCEPT(c) (0x02 + 4 * (c))   /* int16, 0.01 dBm */
#define CAL_DET_SLOPE(c)     (0x04 + 4 * (c))   /* uint16, uV/dB */
#define CAL_TEMP_OFFSET(k)   (0x0A + 2 * (k))   /* int16, 0.01 C, added to TMP117 k */
#define CAL_HEATER_FS_MA(k)  (0x12 + 2 * (k))   /* uint16, full-scale current of group k (0-3) at VDD 3.3 V */
/* 0x1A-0x21: the slow ADC's two detectors, DET_REF and DET_CLK (sensors.h SENS_CAL_DET_INTERCEPT / _SLOPE) */
#define CAL_HEAT_AUTO        0x22   /* uint16: 0001h = the heaters start at power-up (CONTROL[1] set); anything else,
                                     * an erased block's FFFFh included: off until commanded.  Bring-up sets it once the
                                     * board is proven */
#define CAL_HEAT_AUTO_ON     0x0001u
#define CAL_SETPOINT         0x24   /* int16, 0.01 C: the set point taken at power-up, if inside the limits */
#define CAL_AT_SETPOINT      0x26   /* int16, 0.01 C: the set point this block's calibration was taken at; outside the
                                     * limits (an erased FFFFh is): none recorded */
#define CAL_REF_MHZ          0x2A   /* uint16, MHz: the reference the PLL tries first at power-up, if a plan has it (10,
                                     * 25, 50, 100, 125); anything else, an erased FFFFh included: 125 MHz, the drone's
                                     * GPSDO.  For a lab reference autodetect does not try (config.h PLL_AUTO_REFS).
                                     * The same offset on both boards */
#define CAL_WDT_ARM          0x28   /* uint16: 0001h = the FPGA's watchdog armed at power-up (CONTROL[13] set; rp15);
                                     * anything else, an erased FFFFh included: off.  Bring-up sets it once a production
                                     * bitstream with the kicker is in the flash */
#define CAL_WDT_ARM_ON       0x0001u
#define CAL_CRC_OFF          0x7E   /* CRC-16/CCITT of bytes 0x00-0x7D, big-endian */
#define CAL_LEN              0x80
#define CAL_MAGIC            0xCA1Bu

/* events raised by host writes, for the main loop */
#define EV_CONTROL       (1u << 0)
#define EV_REF_HZ        (1u << 1)
#define EV_SYSREF_DELAY  (1u << 2)
#define EV_ATTEN_A       (1u << 3)
#define EV_ATTEN_B       (1u << 4)
#define EV_HEATER_CFG    (1u << 5)
#define EV_ALERT_CLEAR   (1u << 6)
#define EV_BOOTLOADER    (1u << 7)
#define EV_CAL           (1u << 8)
#define EV_REF_FILT      (1u << 9)
#define EV_SETPOINT      (1u << 10)   /* a new set point was taken */
#define EV_WDT_TEST      (1u << 11)   /* KEY_WDT_TEST */
#define EV_IDENTIFY      (1u << 12)   /* KEY_IDENTIFY */
#define REF_FILT_MANUAL  (1u << 15)
#define REF_FILT_FILTB   (1u << 1)    /* reads 1: FILTB is strapped high */

#define BOOT_KEY_VALUE   0xB007u
#define KEY_WDT_TEST     0x0D06u      /* REG_BOOT_KEY: fire the watchdog */
#define KEY_IDENTIFY     0x1DE7u      /* REG_BOOT_KEY: flash the LEDs */
#define IDENTIFY_MS      10000u

void regs_init(void);
uint16_t crc16_ccitt(const uint8_t *p, unsigned n);   /* CRC-16/CCITT-FALSE (poly 1021h, init FFFFh): the CAL block's */

/* ISR side (host_slave.c) */
uint8_t regs_read_live(uint16_t off);
void regs_stage(uint16_t off, uint8_t b);
void regs_commit(void);
void regs_discard(void);
uint32_t regs_lock(void);
void regs_unlock(uint32_t s);

/* main-loop side: atomic against the ISR */
uint16_t regs_get16(uint16_t off);
uint32_t regs_get32(uint16_t off);
void regs_set16(uint16_t off, uint16_t v);
void regs_set32(uint16_t off, uint32_t v);
void regs_clear16(uint16_t off, uint16_t bits);
uint32_t regs_take_events(uint16_t *alert_clear_bits);
uint16_t regs_bad_writes(void);
uint32_t regs_host_ref_hz(void);       /* the last REF_HZ the host wrote */
const uint8_t *regs_cal(void);          /* the 128-byte CAL block */
void regs_cal_load(const uint8_t *cal); /* replace it (boot) */

#endif
