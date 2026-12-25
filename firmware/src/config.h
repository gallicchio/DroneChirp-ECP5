/* config.h - DroneChirp-ECP5 pMCU firmware: constants the schematic and docs/INTERFACES.md fix.
 * Forked from DroneChirp-TXR's pod firmware (rev B, 0.2) on 2026-11-25; firmware/CHANGES-ecp5.md lists every change. */
#ifndef CONFIG_H
#define CONFIG_H

#define FW_VERSION_MAJOR 1
#define FW_VERSION_MINOR 0              /* 1.0: DroneChirp-ECP5 (CHANGES-ecp5.md); the pod's firmware is 0.x */
#define POD_ID 0x44434852u              /* "DCHR": kept, so the gateware's and dctx.py's probe still matches */

/* ---- the netlist this build is for.  16, the default, is rp16 (frozen 2026-12-01 by Schematic agent 4,
 * build/frozen_hw_rp16; the board to be made): rp15 with THERM_N also cutting +5V_HEAT (U1314 inverts it onto the
 * heaters' TPS2121 U1311, OV1/OV2), so the heaters' rail is there only while the arm line is up and no TMP117 has
 * tripped (HEAT_SUPPLY_GATED, below), and the eMMC a Foresee FEMDRW128G-88A19.  15 is rp15 (frozen 2026-12-01,
 * build/frozen_hw_rp15, netlist md5 2076401d): rp14 with the MAX6369's enable WDT_EN on PA0
 * (below), the heater ladder's 6.81 k and BUK98150-55A pass devices.  14 is rp14 (frozen
 * 2026-12-01 18:27, build/frozen_hw_rp14): a 16-bit converter a lane (U412, U413) with the thermistor under its
 * transmit flip-flop, the TMP1075 U513 at 0x5F, the heater arm line HEAT_ARM on PA1, both LEDs lit by a low pin.  13 is
 * rp13 (frozen the same day at 17:59 and superseded, never built): one converter with both detectors and both Kelvin
 * taps, no arm line, the LEDs lit by a high pin.  It is kept as the driver's one-converter case: `make
 * BOARD_NETLIST=13` builds it in build_rp13/, and `make test` runs its unit tests as well.  All have the BOOT0 strap.
 * The heater ladder is rp15's in every build (HEATER_FS_MA_AT_3V3, below): rp13 and rp14 as frozen had 6.04 k. ---- */
#ifndef BOARD_NETLIST
#define BOARD_NETLIST 16
#endif
/* rp16: +5V_HEAT exists only while THERM_N is high, and comes up a few ms after it rises, so its range check
 * (RAIL_BAD) runs only once the heaters have been armed and untripped for HEAT_SUPPLY_SETTLE_MS */
#if BOARD_NETLIST >= 16
#define HEAT_SUPPLY_GATED 1
#define HEAT_SUPPLY_SETTLE_MS 500
#endif

/* ---- the boot strap (rp13: PA14-BOOT0 from the FPGA's ball P20 through 1 k, 10 k down; docs/RECOVERY.md).  The pin
 * selects the ROM bootloader only with the option bit nBOOT_SEL at 0, and the chip leaves the factory with it at 1
 * (RM0444 2.5, Table 8), so the firmware clears it, once in the board's life.  An option-byte write that is cut short
 * (power, a reset) loads the "mismatch" values at the next reset: read protection level 1 and boot forced to the main
 * flash, which nothing on the board can undo (RM0444 3.4.2, its Caution).  So the write waits for all of:
 *   - +3V3 (from VREFINT) and +5V in range on every ADC scan, and the power source known, for BOOT_OPT_SETTLE_MS
 *     without a break: past the plug-in's bounce and the regulators' soft starts;
 *   - CONTROL[0] clear and TX_EN low: nothing is being transmitted, so nothing is lost to the reset that follows;
 *   - the BOOT0 pin low on every pass of that time (were it stuck high, every later reset would end in the ROM);
 *   - nBOOT1 set (with it clear the pin would select the SRAM) and no load error (OPTVERR) from the last reset;
 *   - no attempt yet since power-up (a word in RAM the startup code does not clear), so a write that does not take
 *     cannot become a reset loop.
 * It then mutes everything, kicks the watchdog (500 ms; the erase and the programming take about 30 ms), writes
 * FLASH_OPTR with only that bit changed, and sets OBL_LAUNCH: the reset that loads the new value.  BOOT_OPT reports
 * the bits and the outcome.  The FPGA may reset the pMCU at any time (PMCU_NRST); its firmware holds off while
 * BOOT_OPT says a write is pending (gateware/firmware/recover.c). ---------------------------------------------------- */
#define BOOT0_STRAP 1
#define BOOT_OPT_SETTLE_MS 3000

/* ---- the heater arm line (rp14): HEAT_ARM, PA1, feeds THERM_N's 2.2 k pull-up and has 1 k to ground, so THERM_N is
 * low, and every heater's gate shut, until this pin drives high: with the pMCU blank, in reset, or in its ROM
 * bootloader (which drives PA9, HEAT2_SET, high and pulls PA10, HEAT3_SET, up: AN2606 Table 108).  The firmware raises
 * it once the TMP117s' boot check is over and every sensor that answers holds the cut-off's limits (tmp117.c: found
 * right, or programmed and verified), with at least one answering.  If a sensor's limits could not be verified, it
 * stays low and FAULTS[8] says so; CONTROL[12] arms it all the same (the firmware's own 85 C cut-off still watches).
 * While it is low THERM_N reads low without any sensor being hot, so STATUS[12] is taken only while armed. ---------- */
/* ---- the FPGA's watchdog enable (rp15): WDT_EN, PA0 (pin 11), active high, 10 k to GND (R1027).  The MAX6369's SET2
 * is DONE AND WDT_EN (U1005), SET0 its inverse (U1006), SET1 +3V3: with both high it runs (110: a 10-30 s start-up
 * delay, then a 10-30 s time-out on WDT_KICK, the FPGA's ball V1), otherwise it is disabled (011).  A change applies
 * 300 us later with no power cycle, and arming restarts the start-up delay.  A blank pMCU, one in reset or in its ROM
 * bootloader leaves PA0 floating, so the watchdog stays off.  The firmware drives CONTROL[13]: at power-up the stored
 * flag CAL_WDT_ARM (set by bring-up once a production bitstream with the kicker is in the flash); a host write of
 * CONTROL[13] arms or disarms it at once (not stored: CAL_SAVE stores the flag) ------------------------------------ */
#if BOARD_NETLIST >= 15
#define WDT_EN_PIN 1
#endif

#if BOARD_NETLIST >= 14
#define HEAT_ARM_PIN 1                  /* this board has the line (the pod's RC3 will name its own pin in board.h) */
#define LED_ACTIVE_LOW 1                /* rp14: LED_LOCK (PC13) and LED_HEAT (PC14) sink their LEDs (DS12232: PC13-15
                                         * must not source one); rp13 and the pod: the pins source them */
#endif

/* ---- the host's I2C: I2C1 on PB6/PB7 (pins 45/46, AF6), the pins the STM32's I2C bootloader also uses.  The FPGA
 * is the master (PMCU_SCL/PMCU_SDA, 4.7 k pull-ups on the board).  There is no SYZYGY connector and no R_GA, so the
 * address is fixed, and the slave answers from app_init().  0x31 is the address the pod's R_GA gave on the Brain-1's
 * Port B: the gateware (gateware/firmware/config.c) and dctx.py keep their number. */
#define HOST_I2C_ADDR 0x31

/* ---- ADC channels (INTERFACES 3), in scan order IN2-IN10, IN13 (VREFINT).  Since 2026-11-27 (the coordinator's item 4):
 *   - IN0 (PA0) and IN1 (PA1), the pod's R_GA and VIO_MON and then MON_CC1/MON_CC2, are unconnected and left in analog
 *     mode: the CC lines are read by an ADS7128 beside the USB-C (U1204, sensors_config.h SENS_CC_ADDR), so they no
 *     longer cross the board's cold slot;
 *   - IN6 (PA6) was ALERT_N (gone: the FPGA polls ALERT_LATCH) and now reads ADC_FTUNE: the MC100EP196B's FTUNE node
 *     through 10 k (R1435; 10 k / 10 k from +3V3_DLY with 100 nF, about 1.65 V), which U1407's AIN3 read before.
 * PB10 (IN11) is BAND_B_V1, a GPIO. ------------------------------------------------------------------------------- */
enum {
    ADC_DET_A = 0, ADC_DET_B, ADC_MON_5V, ADC_HEAT4_I, ADC_FTUNE, ADC_MON_2V5_CML,
    ADC_HEAT1_I, ADC_HEAT2_I, ADC_HEAT3_I, ADC_VREFINT, ADC_NCH
};
#define ADC_FULL_SCALE 65520u           /* 12-bit x 16 oversampled, no shift */
#define ADC_VREFINT_CAL_MV 3000u        /* VREFINT_CAL is taken at VDDA = 3.0 V (DS12232) */
/* dividers, numerator/denominator of V_pin / V_rail */
#define DIV_5V_NUM 1
#define DIV_5V_DEN 3                    /* MON_5V: +5V (after the mux) through 20 k / 10 k (R425, R426) */
#define DIV_RAIL_NUM 1
#define DIV_RAIL_DEN 2                  /* 2V5_CML: 10 k / 10 k */

/* ---- USB-C bench power (INTERFACES 3; gen/sch_usb.py: 5.1 k Rd on each CC line, 10 k from each, R1205/R1206, to
 * MON_CC1/MON_CC2).  Since 2026-11-27 the ADS7128 U1204 at 0x10 on the sensors' bus, beside J1201, reads them (its
 * AIN0, AIN1; sensors.c, every SENS_CC_PERIOD_MS), where PA0/PA1 did: the source's Rp current across Rd; the line the
 * cable uses is the higher of the two, the other reads 0 V.  The USB Type-C sink's thresholds: */
#define CC_ATTACH_MV 200                /* below: nothing attached (vRd-Connect) */
#define CC_DEFAULT_MAX_MV 660           /* 0.20-0.66 V: default USB power (500/900 mA) */
#define CC_1A5_MAX_MV 1230              /* 0.66-1.23 V: 1.5 A; 1.23 V and above: 3.0 A */
#define CC_STABLE_READS 2               /* a new class must read the same on this many of U1204's readings, 10 ms
                                         * apart (about 20 ms, as the four 5 ms ADC scans it replaces: the Type-C
                                         * tPDDebounce of 10-20 ms; it also rides out a USB PD message on CC, which a
                                         * source that offers PD sends at attach and this sink ignores).  A reading
                                         * U1204 did not answer counts as 0 V: two in a row and the class is "none" */
enum { CC_NONE = 0, CC_DEFAULT = 1, CC_1A5 = 2, CC_3A0 = 3 };

/* ---- where the power comes from.  The drone's 7-26 V passes the LM74800 (on above 6.0 V) and the INA226 (U1302, 0x44)
 * to the 5 V buck, whose +5V_BUCK has priority in the TPS2121 mux; USB-C's VBUS feeds +5V only when the drone's is
 * absent.  "Drone" while the INA226 reads the input above 6.0 V; otherwise "USB only".  Entering "drone" takes
 * MON_BAD_CYCLES readings in a row; leaving it, one (the safe direction is fast).  If the INA226 is missing or failed,
 * +5V_BUCK above SRC_BUCK_ON_MV (U1310 channel 2) stands in for it: the buck runs only from the drone. */
#define SRC_DRONE_MIN_MV 6000
#define SRC_BUCK_ON_MV 4500
enum { SRC_UNKNOWN = 0, SRC_USB = 1, SRC_DRONE = 2 };

/* ---- the heaters on USB alone (docs/POWER_BUDGET.md: the board takes 1.6-2.2 A from 5 V without them, so only a 3.0 A
 * source leaves room).  With a 3.0 A advertisement a slow limiter holds VBUS's current (U1309 channel 1) at or below
 * USB_I_LIMIT_MA.  Each telemetry cycle (250 ms):
 *     target = clamp(heater power now + (USB_I_TARGET_MA - I_VBUS) x V_VBUS, 0, HEATER_MAX_MW_LIMIT)
 * - above USB_I_LIMIT_MA the cap drops to the target at once, and the heater outputs with it (not at the next TMP117
 *   cycle, and past the loops' 200 mW/s rate limit);
 * - below USB_I_LIMIT_MA - USB_I_HYST_MA it rises towards the target with a USB_RISE_TAU_MS time constant;
 * - between the two it holds: the hysteresis that keeps it from hunting.
 * The target aims at the band's middle, USB_I_TARGET_MA, not at its top: aimed at 2.7 A itself, the INA3221's 106 ms
 * average (lagging a heater ramp by about 8 mA) and its 0.8 mA steps put the current a few mA over the limit, and every
 * cut landed on the edge (test/test_power.c found both).
 * Entering USB-only power (from the drone, or at boot) starts the cap at 0: the first VBUS reading after the switch
 * may be saturated (163.8 mV across 50 mohm is 3.28 A) or straddle the change.  With a 1.5 A or default advertisement,
 * or none, the heaters stay off.  Either way STATUS[13] (ST_USB_LIMIT) says the USB source is what limits them. */
#define USB_I_LIMIT_MA 2700
#define USB_I_HYST_MA 100
#define USB_I_TARGET_MA (USB_I_LIMIT_MA - USB_I_HYST_MA / 2)
#define USB_RISE_TAU_MS 1000

/* ---- rails (mV) for the ADC's fast check (every scan, about 5 ms): +5V, +2V5_CML and +3V3 (VDDA, from VREFINT).
 * +5V's floor is lower than the pod's 4.5 V (SYZYGY's 5 V -10 %).  On USB alone +5V is VBUS_S (RAIL_VBUS_MIN below,
 * 4.36 V) less the TPS2121 (RON 85 mohm at most, -40 to 85 C) and U411's 20 mohm at 2.7 A: 4.08 V.  On the drone at
 * 3.7 A it is about 4.5 V.  Everything on +5V works at 4.1 V: the three TPS7A9401s for 3.3 V (dropout under 0.2 V),
 * the 3.3 V buck, and the heaters at the currents a USB source allows. */
#define RAIL_5V_MIN 4100
#define RAIL_5V_MAX 5500                /* USB-C vSafe5V's top; the TPS2121 cuts VBUS off above 6.04 V */
#define RAIL_3V3_MIN 3135
#define RAIL_3V3_MAX 3465               /* +-5 %: the ECP5's VCCIO tops out at 3.465 V (DS Table 3.2) */
#define RAIL_2V5_MIN 2375
#define RAIL_2V5_MAX 2625
#define RAIL_BAD_SCANS 5
/* +3V3_PLL and +3V3_RF are TPS7A9401s from +5V with EN_UV tied to IN and a ~100 ms soft start.  U410 reads them; if it
 * does not answer, +5V in range for this long stands for "both are up". */
#define LDO_SETTLE_MS 250

/* ---- telemetry on the sensors' I2C bus (monitor.c; docs/INTERFACES.md 4) ---------------------------------------------
 * INA3221 configuration: CH1-3 on, AVG 16 (010), VBUSCT 1.1 ms (100), VSHCT 1.1 ms (100), shunt and bus continuous
 * (111): every channel's average is renewed every 16 x 3 x 2.2 ms = 106 ms.  INA226 (one channel): AVG 16, 1.1 ms,
 * 1.1 ms, continuous (bit 14 reads 1): 4527h, a new average every 35 ms.  Read every MON_PERIOD_MS. */
#define MON_INA_U410_ADDR 0x40          /* A0 to GND: +3V3_PLL, +3V3_RF, +2V5_CML (the pod's) */
#define MON_INA_U411_ADDR 0x41          /* A0 to VS: +5V and +3V3 (the board's whole rails), +2V8_GNSS */
#define MON_INA_U1309_ADDR 0x42         /* A0 to SDA: VBUS, +1V2, +1V2_VCCA */
#define MON_INA_U1310_ADDR 0x43         /* A0 to SCL: +2V5, +5V_BUCK, +3V3_DLY */
#define MON_INA226_ADDR 0x44            /* U1302, A1 to VS and A0 to GND: the drone input */
#define MON_INA226_SMP_ADDR 0x45        /* U1420, A1 and A0 to VS: +2V5_SMP */
#define MON_INA226_HEAT_ADDR 0x46       /* U1312, A1 to VS and A0 to SDA: +5V_HEAT, the heaters alone */
#define MON_TMP1075_ADDR0 0x4C          /* U510-U512 at 0x4C-0x4E */
#if BOARD_NETLIST >= 14
#define MON_TMP1075_U513_ADDR 0x5F      /* rp14: U513's A1 to SCL, so 0x4F is free for the second ADS112C04 (U413) */
#else
#define MON_TMP1075_U513_ADDR 0x4F
#endif
#define MON_INA_CONFIG 0x7527u
#define MON_INA226_CONFIG 0x4527u
#define MON_PERIOD_MS 250
#define MON_FIRST_MS 30                 /* after the TMP117s' boot check: the TMP1075s' first conversion (0.3 + 27.5 ms) */
#define MON_FAIL_COUNT 3                /* bad cycles in a row: the device is failed */
#define MON_RECOVER_COUNT 8             /* good cycles in a row clear it */
#define MON_BAD_CYCLES 2                /* a rail out of (or back in) range on this many cycles in a row */
#define MON_INA_FRESH_MS 120            /* a reading this long after +5V came back: past one 106 ms average */
/* +2V8_GNSS (U411 ch3, 50 mohm): the LP5907-2.8 for the eight BGA524N6 LNAs, switched by GNSS_EN (the FPGA's), which the
 * pMCU cannot see; 0 V at 0 mA is the normal "off".  Bad only when the LNAs draw more than GNSS_ON_MA and the rail is
 * outside GNSS_RAIL_MIN_MV .. GNSS_RAIL_MAX_MV. */
#define GNSS_RAIL_MIN_MV 2700
#define GNSS_RAIL_MAX_MV 2900
#define GNSS_ON_MA 5
/* the board's other rails (docs/POWER_BUDGET.md, gen/sch_power.py), each against what its loads need and its
 * regulator's accuracy:
 *   +1V2       the ECP5-5G's VCC, 1.14-1.26 V (DS FPGA-DS-02012 Table 3.2); TLV62569, 1.20 V after its shunt
 *   +1V2_VCCA  the ECP5-5G's VCCA, 1.164-1.236 V (Table 3.2); TPS7A9401 at 1.209 V, sensed after its shunt
 *   +2V5       VCCAUX 2.375-2.625 V and VCCAUXA 2.374-2.625 V (Table 3.2); TPS7A9401 at 2.535 V
 *   +3V3_DLY   the MC100EP196B's VCC (3.0-3.6 V in PECL mode); TPS7A9401 at 3.30 V: held to +-5 % like +3V3_PLL
 *   +5V_BUCK   the drone buck (5.02 V, VREF +-1 %, before its 20 mohm): +-5 %; checked only on drone power
 *   VBUS       USB-C, after its 50 mohm (VBUS_S): 4.75 V (vSafe5V's floor) less 0.25 V allowed for the cable at 2.7 A
 *              and 0.135 V for the shunt is 4.36 V; 5.5 V vSafe5V's top.  Checked only while a source is attached
 *   VIN        the drone input after the LM74800: on above 6.0 V, off above 28.3 V; the plan's range is 7-26 V (6S
 *              full is 25.2 V), so above 26.0 V is out.  Checked only on drone power
 *   +2V5_SMP   the samplers' and second fan-out's TPS7A9401 at 2.535 V (gen/sch_telem.py): +-5 %, as +2V5_CML
 *   +5V_HEAT   the heaters' own rail (a second TPS2121: the drone's 5 V first, else VBUS): +5V's 4.10-5.50 V.  A
 *              group needs 4.55 V for its 0.50 A (0.5 A x 8.5 ohm + 0.3 V; HEATER_STRING_1R2: 4.50 V for 0.60 A, 0.6 A x
 *              7.0 ohm + 0.3 V); lower happens only on USB, where the
 *              heaters are capped anyway */
#define RAIL_1V2_MIN 1140
#define RAIL_1V2_MAX 1260
#define RAIL_VCCA_MIN 1164
#define RAIL_VCCA_MAX 1236
#define RAIL_5V_BUCK_MIN 4750
#define RAIL_5V_BUCK_MAX 5250
#define RAIL_VBUS_MIN 4360
#define RAIL_VBUS_MAX 5500
#define RAIL_5V_HEAT_MIN RAIL_5V_MIN
#define RAIL_5V_HEAT_MAX RAIL_5V_MAX
#define RAIL_VIN_MIN SRC_DRONE_MIN_MV
#define RAIL_VIN_MAX 26000

/* ---- LMX2572 ------------------------------------------------------------------------------------------------------ */
#define PLL_CE_WAIT_MS 2                /* 7.5.1.1: wait 500 us after CE; 2 ms with the 1 ms tick's granularity */
#define PLL_LOCK_TIMEOUT_MS 100
#define PLL_LOCK_DEBOUNCE_MS 5          /* MUXout high this long = locked */
#define PLL_UNLOCK_DEBOUNCE_MS 2        /* MUXout low this long = lock lost */
#define PLL_RELOCK_WAIT_MS 200          /* after a loss, re-program if not back by then */
#define PLL_SYSREFREQ_DELAY_MS 2        /* after lock, before SysRefReq rises */
#define PLL_SYNC_PULSE_MS 2
#define PLL_SAME_PLAN_TRIES 5          /* autodetect: retries of a plan that has locked before moving on */
/* The reference: 125 MHz, the drone's LBE-1421 GPSDO (the owner, 2026-12-01; sim/PATH_MODEL.md 11.17.9: the LMX2572's
 * in-band floor 6-11 dB lower than at 10 MHz, and no reference harmonic in L1), straight into OSCin (the LTC6957-1 is
 * DNP and its bypass links fitted).  10 MHz stays for a lab reference: autodetect tries PLL_AUTO_REFS in turn, and a
 * host can write REF_HZ for any plan (25, 50 and 100 MHz too, which autodetect skips: with a 125 MHz input this
 * board's 100 MHz plan (R 2, N 50) would lock the VCO at 6.25 GHz, and with a 100 MHz input the 125 MHz plan (R 4,
 * N 80) at 4.0 GHz: wrong frequencies reported as lock.  A 100 MHz lab reference is stored in CAL_REF_MHZ) */
#define REF_HZ_DEFAULT 125000000u
#define PLL_AUTO_REFS { 125000000u, 10000000u }

/* ---- the LMK1D1204's IN_SEL when driven: RFoutB is on IN0, so REFBUF_SEL is driven low ------------------------ */
#define REFBUF_INPUT 0

/* ---- the LTC6957-1's input filter (data sheet Table 2/3: FILTB/FILTA H/H 50 MHz, H/L 160 MHz, L/H 500 MHz, L/L
 * 1200 MHz bandwidth).  FILTB is strapped high by its 10 k pull-up, so only 50 and 160 MHz remain.  Automatic rule:
 * FILTA low for references of 100 MHz and up, else high (its pull-up's reset state); REF_FILT can override it. ---- */
#define REF_FILTA_LOW_FROM_HZ 100000000u  /* (2026-12-01: the LTC6957-1 is DNP and REF IN reaches OSCin through its
                                          * bypass links, so FILTA drives nothing; the rule is kept for a board that
                                          * fits it.  At 125 MHz it reads low) */

/* ---- band select (INTERFACES_POD 3.3 pins 3, 22, 24, 31; gen/bank.py).  Each channel has four filter rows between
 * two pSemi PE42540 SP4T switches: row A 10-350 MHz, row B 200-1100 MHz, row C 900-1875 MHz and row D 200-1875 MHz
 * (C and D stop GNSS L1 in hardware).  The pMCU drives the first switch's V1 and V2 (BAND_x_V1, BAND_x_V2); the second
 * takes V1 inverted (one 74LVC2G14 gate) and V2 itself (gen/sch_bands.py).  PE42540 Table 5 (V1 V2): L L RF1, H L RF2,
 * L H RF3, H H RF4.  The channels are mirror images on the board, so each code is set per channel (app.c's table,
 * gen/bank.py BAND_CODE): channel A's lines are pulled up 100 k (H H: row C), channel B's down (L L: row D).
 * A change mutes the channel (FF_EN_x low), moves V1, then V2, waits BAND_SETTLE_US, then gives FF_EN_x back.
 *   - The PE42540 settles to 0.05 dB of final in 18 us at most after a rising control edge, 45 us after a falling
 *     one (-40 to +85 C; data sheet Table 3).  100 us is more than twice the worst case.
 *   - With its internal negative generator (VSS_EXT grounded) it switches at 25 kHz at most (Table 3 note 1), so no
 *     two control edges of one switch come closer than BAND_EDGE_GAP_US.
 * ------------------------------------------------------------------------------------------------------------------ */
#define BAND_SETTLE_US 100u
#define BAND_EDGE_GAP_US 40u            /* 1 / 25 kHz */

/* ---- heaters (schematic): four groups, TIM1 CH1-CH4 on PA8, PA9, PA10, PA11 (HEAT1-4_SET).  Each PWM's 0-3.3 V
 * passes a 74LVC1G08 gated by THERM_N, then 16.9 k + 1 uF + 16.9 k + 1 uF || 6.81 k (gain 6.81 / 40.61; the poles as
 * tools/heater_design.py prints them), setting 0-0.553 V across the group's 1 ohm sense, i.e. 0-0.553 A at 3.3 V
 * (2026-11-25: five 1.5 ohm 2512s a string, up to 2.5 W a group, so lab-to-prop-wash reaches +-1.5 C).  rp15 raised the
 * full scale from 0.500 A (6.04 k) to the design current x 3.3 / 3.0 (Simulation agent S6, the pod's build/s6/heater/:
 * +3V3 can sag below 3.3 V, and a ladder sized for 0.50 A at 3.3 V would then cap the command); the design current
 * stays the cap (HEATER_GROUP_MAX_MA).
 * HEATER_STRING_1R2 (opt-in: `DRONECHIRP_HEATER=1r2 make ...`, the name gen/ and sim/ use; 2026-11-27,
 * docs/STACK_8LAYER_PLAN.md 3 item 17; an option, not for release: docs/THERMAL.md 11): five 1.2 ohm 2512s and the divider's
 * 7.5 k (gain 7.5 / 41.3: 0-0.599 A), up to 3.0 W a group.  src/gen/heater_params.h holds both sets of gains. ------ */
#if defined(HEATER_STRING_1R2)
#define HEATER_FS_MA_AT_3V3 599         /* full-scale current with VDD = 3.3 V; scales with the measured VDD */
#define HEATER_GROUP_MAX_MA 600         /* the design current: each group's cap whatever the full scale and the supply */
#define HEATER_GROUP_MAX_MW 3000        /* 0.6 A x 5 V (the full scale gives 2995 mW at 5.0 V, so that limits first) */
#else
#define HEATER_FS_MA_AT_3V3 553         /* full-scale current with VDD = 3.3 V; scales with the measured VDD */
#define HEATER_GROUP_MAX_MA 500         /* the design current: each group's cap whatever the full scale and the supply (the
                                         * ladder goes to 553 mA, design x 3.3 / 3.0, with S6's low-supply change: then
                                         * a PWM at 100 % would give more than the strings are rated for) */
#define HEATER_GROUP_MAX_MW 2500        /* 0.5 A x 5 V */
#endif
#define HEATER_SENSE_MOHM 1000          /* 1 ohm sense resistor */
#define HEATER_PWM_TOP 4095u            /* TIM1 ARR: 16 MHz / 4096 = 3.9 kHz before the 2-pole RC filter */
#define HEATER_MAX_MW_DEFAULT 9000      /* the four groups' total on the drone (this board's own 5 A heater buck; prop wash
                                         * uses about 6.7-7.8 W on 6 layers, 7.5-8.8 W on 8); on USB alone the limiter
                                         * above caps it further, on the drone F1301's cap below (and USB_ATTACHED_* with
                                         * USB attached too) */
#define HEATER_MAX_MW_LIMIT 9000
/* On the drone with USB also attached (the bench): if the drone input drops, both TPS2121s move to VBUS, the board's +5V
 * and the heaters together, for the cycle before the USB limiter acts.  The heaters' total is therefore held at
 *     (USB_I_LIMIT_MA - I_+5V) x USB_ATTACHED_V_MV,
 * I_+5V being U411 ch1's (+5V without the heaters, which are on +5V_HEAT), each telemetry cycle (thermal agent 2,
 * 2026-11-26).  The heaters are current sinks (each group's current is its command over +5V_HEAT, about 5.0 V on the
 * drone's buck), so after the switch they draw that power over 5.0 V: with 4.6 V here, 8 % under USB_I_LIMIT_MA - I_+5V,
 * and VBUS carries at most 2.7 A, not the 3.46 A the fixed 7 W gave at docs/POWER_BUDGET.md's 1.94 A typical board.
 * 4.6 V is about what VBUS is at 2.7 A (vSafe5V's 4.75 V less the 50 mohm and a short cable).  At 1.94 A the cap is
 * 3.5 W; at 1.6 A, 5.1 W.  U411 unreadable: USB_ATTACHED_I5V_FALLBACK_MA, the board's maximum, i.e. no heat.  The fixed
 * HEATER_DRONE_WITH_USB_MW (7000) it replaces assumed a 1.6 A board. */
#define USB_ATTACHED_V_MV 4600
#define USB_ATTACHED_I5V_FALLBACK_MA 2860   /* docs/POWER_BUDGET.md: +5V at every maximum, heaters apart (2.86 A until
                                             * 2026-12-09; rp17's budget gives 2.73 A, and any fallback above 2.7 A
                                             * leaves the heaters off, as this one does) */
#define HEATER_OVERTEMP_C100 8500       /* any sensor above 85 C: heaters off, outputs muted */
#define HEATER_OVERTEMP_CLEAR_C100 8000
#define HEATER_OVERTEMP_CLEAR_MS 10000
#define HEATER_ZONE_BAND_C100 20        /* "all four loops within 0.2 C" */
#define HEATER_ZONE_OUT_SAMPLES 3       /* consecutive samples outside the band = an excursion */
#define HEATER_WARMUP_TIMEOUT_S 1200    /* warm-up ends after 20 min even if the zone never reaches the set point */
#define HEATER_I_FAULT_MA 40            /* |measured - commanded| beyond 40 mA + 10 % ... */
#define HEATER_I_FAULT_MS 3000          /* ... for this long = heater fault */
/* The stuck-loop trip (Thermal agent T2, 2026-12-01): a group's measured current above its command by more than
 * HEATER_STUCK_MA, or above its design current (HEATER_GROUP_MAX_MA) by more than HEATER_STUCK_OVER_MA, for
 * HEATER_STUCK_MS (well past the ladder's poles): its set line or its loop drives it whatever the firmware commands.
 * rp14 drops HEAT_ARM, which shuts every group's gate; rp13, with no arm line, zeroes every PWM.  Latched until a reset,
 * the group named in HEAT_STATE[15:12].  Without it, T2's fault bound (a loop stuck at half supply) is cut only when a
 * loop sensor reaches 85 C, and for some groups never.  HEATER_STUCK_OVER_MA is this firmware's allowance for the
 * current's measurement at the design current (the sense's 1 %, the ADC, the op-amp's offset): 25 mA, 5 % of 0.50 A.
 * The same numbers as the pod's. */
#define HEATER_STUCK_MA 50
#define HEATER_STUCK_OVER_MA 25
#define HEATER_STUCK_MS 2000
/* The zone's set point is a number for each campaign (strategy review A12; thermal agent T1, 2026-12-01, docs/THERMAL.md
 * 14, from the plate model, not measured).  Every loop regulates only while the set point is 26-61 C above the air in
 * flight, so: set point = the flight's air + 55 C, held between 25 and 65 C; above 36 C air, the air + 29 C, up to
 * 70 C (the coordinator, 2026-12-01: +55 C, not +58, keeps every loop regulating with +5V_HEAT at its 4.67 V drone
 * minimum; docs/CAMPAIGN.md).  65 C, the default, serves air from about +10 to +36 C.
 *   - SETPOINT_MAX 70 C: at 70 C on a 40 C day the parts rated for 85 C ambient that dissipate nothing (the PE42540s,
 *     the HD3SS3212, the baluns, the SAWs) sit at 68-78 C, 7 C under their rating; the PLL's junction is near 92 C of
 *     125.  SETPOINT_MIN 25 C: nothing limits it but use (25 C serves air down to about -30 C).
 *   - The over-temperature levels stay 85 / 80 C at every set point.
 *   - A calibration holds at the set point it was taken at: the level moves 0.010 dB a degree (0.048 at the flip-flop's
 *     data-sheet bound) and the delay about 2 ps, so SETPOINT_CAL_TOL is 0.10 C (0.001 dB, 0.2 ps).  The CAL block
 *     records that set point (CAL_AT_SETPOINT) and HEAT_STATE says when the one in use differs.
 *   - A new set point is taken only with the outputs off (CONTROL[0] clear): it voids the calibration and the zone needs
 *     minutes to settle again.  It restarts the warm-up.
 * At power-up the set point is the stored one (CAL_SETPOINT) if that is inside the limits, else the default. */
#define SETPOINT_DEFAULT_C100 6500
#define SETPOINT_MIN_C100 2500
#define SETPOINT_MAX_C100 7000
#define SETPOINT_CAL_TOL_C100 10
/* "A loop at its floor or its limit" (HEAT_STATE[2]): a running loop under HEATER_FLOOR_MW or over HEATER_LIMIT_PCT % of
 * what its group can make, or the four together over that share of the cap in force, held HEATER_LIMIT_HOLD_MS either
 * way: the set point is wrong for the air, or the supply is short, which the +-0.2 C band alone does not show (T1).
 * "Ready to map" (HEAT_STATE[3]) is more than "warm-up over": all four loops inside the band for the whole window, no
 * loop at a floor or limit, and the heaters' total, averaged over HEATER_AVG_S (one TMP117 step times Kp is 5 mW on a
 * loop, so the raw total jitters), changed by less than HEATER_READY_MW between now and HEATER_READY_S ago.  In T1's
 * transients (take-off and hover-to-transit, 0 and 40 C air, both boards' models) that marks the level within 10^-3
 * of its end value: 5-7 min after a cold or mild take-off, 9-10 min after a hot one.  HEAT_STATE[9:8] grades it: 1
 * that; 2 less than HEATER_READY2_MW over HEATER_READY2_S (3 x 10^-4); 3 grade 2 held HEATER_READY2_S more (10^-4). */
#define HEATER_FLOOR_MW 50
#define HEATER_LIMIT_PCT 95
#define HEATER_LIMIT_HOLD_MS 10000
#define HEATER_AVG_S 10
#define HEATER_READY_MW 30
#define HEATER_READY_S 120
#define HEATER_READY2_MW 18
#define HEATER_READY2_S 180

/* ---- F1301, the drone input's fuse: the heaters' input-current cap (thermal agent 2, 2026-11-26; docs/THERMAL.md 7).
 * F1301 carries the board's whole drone current, heaters included (their buck is after U1302's shunt).  The 5 A part
 * first fitted (Littelfuse 0466005.NRHF) is undersized for a 2S pack: the board alone at maximum load at 6.0 V draws
 * 2.65 A, and with a 9 W warm-up 4.50 A (docs/POWER_BUDGET.md), against its 3.75 A continuous at 25 C and 3.2 A at 62 C.
 * The coordinator's fix (2026-11-26) is the uprate: Littelfuse 0437008.WR (437 Series, 1206 ceramic, fast-acting, 8 A,
 * 32 V AC / 35 V DC, 50 A interrupting, 8 mohm; LCSC C206954; datasheets/0437008.WR_C206954.pdf), the same pads, so that
 * 4.50 A sits under 0.75 x its re-rated rating at the hottest modelled case, the drone parked in still 40 C air (F1301
 * at 62 C): 0.75 x 8 A x 0.889 = 5.33 A.  Since 2026-12-24 the part is Schurter's 3413.0327 (8 A, time-lag), because the 437
 * breaks 50 A only and a LiPo pack gives more: 0.75 x 8 A x 0.855 = 5.13 A at 62 C.  This cap is the second line.  FUSE_IN_PART says which part is fitted: the
 * tables below must be the fitted part's.
 * Each maker re-rates its part with the ambient ("Temperature Re-rating Curve", read off the figure; each datasheet's own
 * example agrees: the 437 at 75 C 0.85, the 466 at 70 C 0.80), on top of a rule for continuous use (the 437's 80 %, the
 * 466's 75 %; FUSE_IN_CONT_PCT takes 75 for both, the coordinator's sizing rule).
 * The heaters' total is capped so that the drone current, U1302 (INA226 0x44), stays at or below FUSE_IN_PCT % of that
 * derated rating at F1301's temperature, read by U1413 (TMP1075 0x5D, TEMPX2[FUSE_IN_TMPX_K], 5.7 mm away; the thermal
 * model puts it 1.7-3 C above F1301's spot, the safe side):
 *     I_lim(T) = FUSE_IN_PCT % x FUSE_IN_CONT_PCT % x FUSE_IN_RATED_MA x K(T)
 *     the 3413, 8 A: 4.20 A at 25 C, 3.80 A at 50 C, 3.44 A at 70 C and above (the curve held at its 70 C point)
 *     the 437, 8 A: 4.20 A at 25 C, 3.86 A at 50 C, 3.65 A at 70 C and above
 *     the 466, 5 A: 2.63 A at 25 C, 2.36 A at 50 C, 2.10 A at 70 C and above
 * Each telemetry cycle, as the USB limiter above:
 *     target = heater power now + (I_lim - FUSE_IN_HYST_MA / 2 - I_in) x V_in x FUSE_IN_EFF_PCT %
 * (the heaters' buck's efficiency taken low: a cut then undershoots a little and the next cycle finishes it; the
 * steady state is I_in at the band's middle whatever the efficiency).  Above I_lim the cap drops to the target at once;
 * below I_lim - FUSE_IN_HYST_MA it rises towards it with USB_RISE_TAU_MS; between, it holds.  It starts at
 * HEATER_MAX_MW_LIMIT on entering drone power (the loops ramp at 200 mW/s; the fuse is a slow, thermal part).
 * U1413 unreadable: the FUSE_IN_FALLBACK_C point (the hottest modelled case puts F1301 at 62 C).  U1302 unreadable (the
 * source then comes from +5V_BUCK): no measured I_in, so a fixed estimate,
 *     FUSE_IN_EFF_PCT % x FUSE_IN_FALLBACK_VIN_MV x I_lim - +5V_BUCK's power (U1310 ch2: the board without its heaters)
 * with a 2S pack's sagging 6.0 V for V_in.
 * What it costs with the 437: on a 2S pack at 6.0 V, maximum board load, prop wash's 7.4 W (U1413 near 9 C, I_lim 4.4 A)
 * draws 4.0 A: no cut; in the lab (29 C, 4.1 A) none either.  It binds only warm and heavy, e.g. at 62 C (3.75 A) a
 * 9 W warm-up at maximum load on 6.0 V is held to about 5.5 W, where the zone needs almost none.  On 3S and up, and on
 * USB alone (F1301 then carries nothing), never.  With the 466 it would hold prop wash to about 5 W at 6.0 V. */
#ifndef FUSE_IN_PART
#define FUSE_IN_PART 3413                   /* 3413: Schurter 3413.0327, 8 A time-lag (2026-12-24); 437: 0437008.WR, 8 A; 466: 0466005.NRHF, 5 A */
#endif
#define FUSE_IN_T_C { -40, -20, 0, 25, 40, 50, 60, 70 }
#if FUSE_IN_PART == 437
#define FUSE_IN_RERATE_PERMILLE { 1252, 1161, 1080, 1000, 951, 919, 894, 870 }
#define FUSE_IN_RATED_MA 8000
#elif FUSE_IN_PART == 3413                  /* UST 1206's derating curve, read off the figure: 116 % at -40 C, 82 % at 70 C, 71 % at 90 C */
#define FUSE_IN_RERATE_PERMILLE { 1160, 1125, 1075, 1000, 940, 905, 865, 820 }
#define FUSE_IN_RATED_MA 8000
#elif FUSE_IN_PART == 466
#define FUSE_IN_RERATE_PERMILLE { 1150, 1120, 1075, 1000, 945, 900, 855, 800 }
#define FUSE_IN_RATED_MA 5000
#else
#error "FUSE_IN_PART: 3413, 437 or 466"
#endif
#define FUSE_IN_CONT_PCT 75                 /* the coordinator's sizing rule (the 437's maker says 80, the 466's 75) */
#define FUSE_IN_PCT 70                      /* the margin under the derated rating */
#define FUSE_IN_HYST_MA 100
#define FUSE_IN_EFF_PCT 85                  /* LM76005 at 5 V, 2 A: about 88-93 % from 6-24 V; taken low */
#define FUSE_IN_FALLBACK_C 70
#define FUSE_IN_FALLBACK_VIN_MV 6000
#define FUSE_IN_TMPX_K 5                    /* U1413: the sixth of SENS_TMPX_ADDRS (sensors_config.h) */

/* ---- TMP117 (Table 7-6: MOD 00 continuous, CONV 010, AVG 01 = 8 x 15.5 ms every 250 ms; T/nA = 1 therm mode and
 * POL = 0 active-low ALERT, for THERM_N.  Also programmed into each sensor's EEPROM, with THigh = 85 C and TLow =
 * 80 C (HEATER_OVERTEMP_C100, HEATER_OVERTEMP_CLEAR_C100): the hardware heater cut-off) --------------------------- */
#define TMP117_ADDR0 0x48
#define TMP117_CONFIG 0x0130
#define TMP117_PERIOD_MS 250
#define TMP117_FAIL_COUNT 3             /* consecutive failed or implausible reads = sensor failed */
#define TMP117_STILL_COUNT 3            /* cycles running without a new conversion = it has stopped measuring */
#define TMP117_RECOVER_COUNT 8          /* consecutive good reads before a failed sensor is trusted again */
#define TEMP_PLAUSIBLE_MIN_C100 (-4000)
#define TEMP_PLAUSIBLE_MAX_C100 12500

/* ---- ADL5904 detector defaults.  Its VRMS output, Table 1 at 10 MHz and 25 C over -25 to -10 dBm: 36.5 mV/dB,
 * intercept -35.2 dBm, so P = VRMS / slope + intercept at the detector's input; specified over -30 to +15 dBm (VRMS
 * about 0.19-1.83 V).  The tap is 220 ohm from the line into 49.9 ohm || the ADL5904: 14.6 dB of coupling.  VRMS
 * reaches PA2/PA3 through 1 k.  CAL holds the per-board slope and intercept. ---------------------------------------- */
#define DET_SLOPE_UV_PER_DB 36500
#define DET_INTERCEPT_CDBM (-3520)

/* ---- watchdog -------------------------------------------------------------------------------------------------- */
#define WATCHDOG_MS 500

#endif
